"""Advice fixes from the 2026-11-24 analytics audit (docs/audit/2026-11-24-analytics-audit.md).

Each test names the finding it pins. Synthetic inputs where possible (aggregates only, no rows
from the data repo); the few real-data checks skip when var/ is not built.
"""

import json
import math
import os
from types import SimpleNamespace

import polars as pl
import pytest

from asgi_client import call
from stratejaiz.config import load_config
from stratejaiz.settings import Settings

INTERCEPT = 0.10979560319875378  # M2 intercept on the current build: sigmoid = 0.5274
EVEN_BLUE = 1 / (1 + math.exp(-INTERCEPT))


class FakeCtx:
    """Gold tables by name, default Settings and an M2 with only an intercept."""

    def __init__(self, **tables: pl.DataFrame) -> None:
        self.gold = tables
        self.settings = Settings()
        self.m2 = SimpleNamespace(win=SimpleNamespace(intercept_=[INTERCEPT]))
        self.team_names = {"A": "Team A", "B": "Team B"}

    def table(self, name: str) -> pl.DataFrame:
        return self.gold[name]


# -- H1 / M8: the draft win chance counts the side once, each lane on its own ----------------


def test_p_even_is_the_m2_mirror_lane_for_blue_and_its_complement_for_red():
    from stratejaiz.advise.draft_chance import p_even

    ctx = FakeCtx()
    assert p_even(ctx, "blue") == pytest.approx(0.5274, abs=1e-4)
    assert p_even(ctx, "red") == pytest.approx(1 - 0.5274, abs=1e-4)


def test_five_mirror_lanes_leave_the_start_where_it_was_on_either_side():
    from stratejaiz.advise.draft_chance import combine

    # A mirror lane reads 52.7% for blue and 47.3% for red (M2 intercept). The old mean of
    # (p - 0.5) put five of them on blue at about 55.3%.
    assert combine(0.5252, [EVEN_BLUE] * 5, EVEN_BLUE) == pytest.approx(0.5252, abs=1e-6)
    assert combine(0.4748, [1 - EVEN_BLUE] * 5, 1 - EVEN_BLUE) == pytest.approx(0.4748, abs=1e-6)


def test_the_same_draft_seen_from_red_is_the_complement_of_blue():
    from stratejaiz.advise.draft_chance import combine

    blue = combine(0.53, [0.58, 0.49, 0.61], EVEN_BLUE)
    red = combine(0.47, [0.42, 0.51, 0.39], 1 - EVEN_BLUE)
    assert blue + red == pytest.approx(1.0, abs=1e-9)


def test_a_favoured_pick_never_lowers_the_chance():
    from stratejaiz.advise.draft_chance import combine

    # M8: a lane 0.3 pts above the even lane next to one 5 pts above. With the mean of lane
    # edges the chance went down; each lane now adds its own log-odds edge.
    one = combine(0.5252, [0.58], EVEN_BLUE)
    two = combine(0.5252, [0.58, 0.53], EVEN_BLUE)
    assert one > 0.5252 and two > one
    assert combine(0.5252, [0.58, 0.50], EVEN_BLUE) < one  # a lane behind the even lane costs


def test_p_fair_is_one_half_for_the_even_lane_and_the_same_lane_reads_the_same_on_both_sides():
    from stratejaiz.advise.draft_chance import fair

    assert fair(EVEN_BLUE, EVEN_BLUE) == pytest.approx(0.5)
    assert fair(0.56, EVEN_BLUE) == pytest.approx(1 - fair(0.44, 1 - EVEN_BLUE))


def _score_with_lane(p_win: float, p_fair: float, even: float) -> dict:
    lane = {"p_win": p_win, "p_fair": p_fair, "basis_games": 30, "counted": True, "source": "x"}
    return {
        "overall": {"p_even": even, "win_chance": 0.5},
        "roles": [
            {
                "role": "mid",
                "ours": "Azir",
                "theirs": "Orianna",
                "expected_enemy": None,
                "answer": None,
                "lane": lane,
                "their_comfort": None,
                "comfort": None,
                "ours_role_games": 50,
                "theirs_role_games": 50,
            }
        ],
        "coverage": {"n": 0, "score": None, "covered": 0},
    }


def test_draft_story_judges_lanes_against_the_sides_even_lane_not_fifty_percent():
    from stratejaiz.advise.draft_story import _roles

    # Blue 52% is below blue's even lane (52.7%): behind, though the old rule said even.
    blue = _roles(_score_with_lane(0.52, 0.4926, EVEN_BLUE), 10.0, "B")
    assert [c["kind"] for c in blue] == ["lane_risk"]
    assert blue[0]["baseline"] == pytest.approx(EVEN_BLUE, abs=1e-4)
    # Red 49% is above red's even lane (47.3%): not behind, though the old rule said behind.
    red = _roles(_score_with_lane(0.49, 0.5173, 1 - EVEN_BLUE), 10.0, "B")
    assert [c["kind"] for c in red] == []


def test_plan_lane_cards_read_favoured_or_behind_from_p_fair():
    from stratejaiz.advise.insights import _plan

    lane = {
        "role": "mid",
        "ours": "Azir",
        "theirs": "Orianna",
        "p_lane": 0.52,
        "p_fair": 0.4926,
        "basis_games": 30,
        "counted": True,
    }
    plan = {
        "lanes": [lane],
        "phases": [],
        "conditions": {"windows": {"ours": [], "theirs": []}, "their_comfort": []},
        "estimate": {"p_even": EVEN_BLUE},
    }
    card = _plan(plan, 10.0)[0]
    assert card["tone"] == "them" and "behind" in card["headline"]
    assert card["baseline"] == pytest.approx(EVEN_BLUE, abs=1e-4)


def test_game_plan_lanes_push_and_survive_on_p_fair():
    from stratejaiz.advise.game_plan import _lanes

    ln = {
        "role": "mid",
        "ours": "Azir",
        "theirs": "Orianna",
        "p_lane": 0.55,  # the old rule: push (>= 0.53)
        "p_fair": 0.5226,  # against blue's even lane: even
        "counted": True,
        "basis_games": 30,
        "n": 30,
    }
    prep = {"lanes": [ln], "builds": []}
    match = {"expectations": [], "ganks": {}, "jungle": {}, "jungle_scope": "team"}
    out = _lanes(prep, match, Settings().lane)
    assert out[0]["style"] == "even" and out[0]["p_fair"] == 0.5226


# -- H2 / H3 / M3: snowball and comeback rates ------------------------------------------------


def _identity_table(**cols):
    base = {"team_id": ["A", "B"], "n": [80, 40], "low_data": [False, False]}
    return pl.DataFrame({**base, **cols})


def test_snowball_n_is_the_games_led_or_trailed_and_a_missing_rate_has_no_part():
    from stratejaiz.advise.snowball import parts

    row = {
        "n": 85,
        "lead_conversion": 10 / 12,
        "comeback_rate": None,
        "lead15_games": 12,
        "behind15_games": 0,
    }
    p = parts(row)
    assert p["lead"] == {"rate": 10 / 12, "n": 12, "wins": 10, "low_data": False}
    assert p["behind"] is None
    # Gold built before the columns existed falls back to all games (until the rebuild).
    old = parts({"n": 85, "lead_conversion": 0.5, "comeback_rate": 0.2})
    assert old["lead"]["n"] == 85 and old["behind"]["wins"] == 17
    # A team that never led has a null rate but games (Zeu5 Esports: 4 games): no part, no crash.
    small = parts({"n": 4, "lead_conversion": None, "comeback_rate": 0.0})
    assert small["lead"] is None and small["behind"]["n"] == 4


def test_league_snowball_rate_is_pooled_over_games_not_a_mean_of_team_rates():
    from stratejaiz.advise.snowball import league

    table = _identity_table(
        lead_conversion=[0.9, 0.0],
        comeback_rate=[0.2, 0.5],
        lead15_games=[20, 1],
        lead15_wins=[18, 0],
        behind15_games=[10, 10],
        behind15_wins=[2, 5],
    )
    lg = league(table)
    assert lg["lead"] == pytest.approx(18 / 21)  # the unweighted mean would be 0.45
    assert lg["behind"] == pytest.approx(7 / 20)


def test_identity_cards_skip_a_null_rate_and_carry_the_games_led_as_n():
    from stratejaiz.advise.insights import _identity

    ctx = FakeCtx(
        team_identity=_identity_table(
            lead_conversion=[None, 0.8],
            comeback_rate=[0.25, 0.1],
            lead15_games=[0, 30],
            behind15_games=[8, 10],
        )
    )
    cards = _identity(ctx, "A", "Team A", 10.0)  # crashed with a TypeError before (H2)
    assert [c["category"] for c in cards] == ["Comebacks"]
    assert cards[0]["n"] == 8 and cards[0]["low_data"]  # 8 trailing games, not 80 (H3)
    assert cards[0]["baseline"] == pytest.approx((2 + 1) / 18, abs=1e-4)  # pooled (M3)


def test_game_plan_snowball_condition_is_none_when_a_rate_is_missing():
    from stratejaiz.advise.game_plan import _snowball

    assert _snowball({"n": 4, "lead_conversion": None, "comeback_rate": 0.0}) is None
    full = _snowball(
        {
            "n": 80,
            "lead_conversion": 0.8,
            "comeback_rate": 0.2,
            "lead15_games": 20,
            "behind15_games": 5,
        }
    )
    assert full["n"] == 20 and full["lead_n"] == 20 and full["behind_n"] == 5
    assert full["low_data"]  # 5 trailing games


def test_playbook_snowball_plays_use_the_games_led_and_skip_null_rates():
    from stratejaiz.advise.draft_analysis import _plays

    empty = pl.DataFrame(
        {"team_id": [], "objective": []}, schema={"team_id": str, "objective": str}
    )
    tend = pl.DataFrame(
        {
            "team_id": ["A"],
            "n": [60],
            "low_data": [False],
            "lead_conversion": [None],
            "comeback_rate": [0.3],
            "behind15_games": [10],
            "lead15_games": [0],
            "early_kills_per_game": [2.5],
        }
    )
    ctx = FakeCtx(
        jungle_paths_team=empty.select("team_id"), objective_windows=empty, team_tendencies=tend
    )
    plays = {p["kind"]: p for p in _plays(ctx, "A")}
    assert "snowball" not in plays
    assert plays["comeback"]["n"] == 10 and plays["early_kills"]["n"] == 60


def test_org_identity_reports_the_games_behind_each_rate():
    from stratejaiz.advise.orgs import _identity

    ctx = FakeCtx(
        team_identity=_identity_table(
            lead_conversion=[0.8, None],
            comeback_rate=[0.2, None],
            lead15_games=[25, 0],
            behind15_games=[15, 0],
            grub_share=[0.5, 0.5],
            dragon_share=[0.5, 0.5],
            blind_pick_share=[0.3, 0.3],
        )
    )
    row = _identity(ctx, "A")
    assert (row["n"], row["lead_n"], row["behind_n"]) == (80, 25, 15)
    assert _identity(ctx, "B")["lead_n"] is None


# -- M4 / I3: certainty ----------------------------------------------------------------------


def test_comfort_interval_and_test_use_the_raw_record_while_the_shown_value_stays_shrunk(
    monkeypatch,
):
    from stratejaiz.advise import insights
    from stratejaiz.advise.certainty import certify, wilson

    sig = [
        {"champion": "Azir", "wins": 9, "picks": 10, "shrunk_wr": 0.7, "base_wr": 0.5},
    ]
    monkeypatch.setattr(insights, "signature_picks", lambda *a, **k: sig)
    card = certify(insights._comfort(FakeCtx(), "A", 10.0))[0]
    lo, hi = wilson(0.9, 10)
    assert card["value"] == 0.7
    assert (card["ci_low"], card["ci_high"]) == (round(lo, 4), round(hi, 4))


def test_most_played_cards_are_descriptive_with_no_clear_or_maybe():
    from stratejaiz.advise.certainty import certify

    card = {"kind": "most_played", "value": 0.4, "baseline": 0.1, "n": 40, "score": 1.0}
    assert certify([card])[0].get("certainty") is None


# -- M5: the "other teams" marker is the other teams' rate ----------------------------------


def test_ban_and_their_comfort_cards_mark_other_teams_at_the_base_rate():
    from stratejaiz.advise.draft_story import _bans, _roles

    champ = {"champion": "Azir", "wins": 8, "picks": 10, "edge": 0.1, "base_wr": 0.5}
    book = {"roles": [{"role": "mid", "champions": [champ]}]}
    ban = _bans(book, set(), {}, 10.0, "B")[0]
    assert ban["value"] == 0.8 and ban["baseline"] == 0.5  # was 0.8 - 0.1 = 0.7
    score = _score_with_lane(0.5, 0.5, 0.5)
    score["roles"][0]["lane"] = None
    score["roles"][0]["their_comfort"] = {"picks": 10, "wins": 8, "edge": 0.1, "base_wr": 0.5}
    comfort = next(c for c in _roles(score, 10.0, "B") if c["kind"] == "their_comfort")
    assert comfort["baseline"] == 0.5


# -- M6 / M7: dragon and Herald wording, thesis phrases --------------------------------------


def _dragons_report(shares: dict[str, float]) -> dict:
    elements = [
        {
            "element": e,
            "share": s,
            "drakes": 40,
            "soul_wr": None,
            "league_soul_wr": None,
        }
        for e, s in shares.items()
    ]
    lanes = [
        {"lane": "top", "share": 0.4, "league_share": 0.3, "drops": 30},
        {"lane": "bot", "share": 0.2, "league_share": 0.35, "drops": 30},
    ]
    return {"elements": elements, "herald": {"lanes": lanes, "drops": 30}}


def test_dragon_cards_follow_the_settings_lines_with_neutral_words_between(monkeypatch):
    from stratejaiz.advise import insights

    report = _dragons_report({"Infernal": 0.65, "Ocean": 0.55, "Mountain": 0.35})
    monkeypatch.setattr(insights, "dragons_report", lambda *a: report)
    cards = {c.get("element"): c for c in insights._dragons(FakeCtx(), "A", "red", 10.0)}
    assert (
        cards["Infernal"]["stance"] == "fight_for" and "fight for" in cards["Infernal"]["headline"]
    )
    assert cards["Ocean"]["stance"] == "even" and "close to even" in cards["Ocean"]["headline"]
    assert cards["Mountain"]["stance"] == "give_up" and "give up" in cards["Mountain"]["headline"]


def _thesis_card(category, value, baseline, **extra):
    return {
        "id": category,
        "kind": "herald" if category == "Herald" else "dragon",
        "category": category,
        "value": value,
        "baseline": baseline,
        "n": 40,
        "low_data": False,
        "score": 1.0,
        "headline": f"{category} card",
        **extra,
    }


def test_thesis_names_the_herald_lane_and_never_says_skip_herald():
    from stratejaiz.advise.thesis import thesis

    below = _thesis_card("Herald", 0.2, 0.35, lane="bot")
    assert thesis("X", [below]) is None  # one lane below the league is not "skip Herald"
    above = _thesis_card("Herald", 0.4, 0.3, lane="top")
    assert thesis("X", [above])["text"] == "X release Herald top."


def test_thesis_dragon_phrase_follows_the_card_stance():
    from stratejaiz.advise.thesis import thesis

    even = _thesis_card("Dragons", 0.55, 0.5, element="Ocean", stance="even")
    assert thesis("X", [even]) is None  # 55% is between the lines: no "fight for"
    fight = _thesis_card("Dragons", 0.65, 0.5, element="Infernal", stance="fight_for")
    assert thesis("X", [fight])["text"] == "X fight for Infernal drakes."


# -- M9: the league ban share covers the same patch window ----------------------------------


def test_league_ban_share_uses_the_same_patch_window_as_theirs():
    from stratejaiz.advise.draft_story import _league_ban_share

    ctx = FakeCtx(
        team_champion_stats=pl.DataFrame(
            {"patch": ["15.1", "16.1"], "champion": ["Azir", "Azir"], "bans_by_team": [90, 2]}
        ),
        teams=pl.DataFrame({"games": [100, 100]}),
        patch_games=pl.DataFrame({"patch": ["15.1", "16.1"], "games": [80, 20]}),
    )
    assert _league_ban_share(ctx, "Azir") == pytest.approx(92 / 200)
    assert _league_ban_share(ctx, "Azir", "16.1") == pytest.approx(2 / 40)


# -- L2: lane basis --------------------------------------------------------------------------


def test_lane_basis_adds_the_capped_form_weight_and_the_prior_starts_from_the_even_lane(
    monkeypatch,
):
    from stratejaiz.advise import lane_estimate

    report = {"n": 3, "p_win": 0.6, "low_data": True}
    neutral = {"games": 40, "form": 0.0}
    monkeypatch.setattr(lane_estimate, "lane_report", lambda *a: report)
    monkeypatch.setattr(lane_estimate, "form", lambda *a: neutral)
    est = lane_estimate.estimate(
        FakeCtx(), "mid", "Azir", "Orianna", "blue", (None, None), ("A", "B")
    )
    assert est["basis_games"] == 13  # 3 matchup games + W 10 (capped), not 3 + 40
    assert est["prior"] == pytest.approx(EVEN_BLUE, abs=1e-4)  # even form = the even lane


# -- L3: what-changed interval ---------------------------------------------------------------


def test_change_interval_is_newcombes_and_holds_at_zero_and_one_hundred_percent():
    from stratejaiz.advise.changes import diff_interval

    # Newcombe (1998), method 10: 56/70 vs 48/80 -> 0.0524 to 0.3339; 10/10 vs 0/10 -> 0.6075 to 1.
    _, lo, hi = diff_interval(56, 70, 48, 80)
    assert lo == pytest.approx(0.0524, abs=1e-4) and hi == pytest.approx(0.3339, abs=1e-4)
    _, lo, hi = diff_interval(10, 10, 0, 10)
    assert lo == pytest.approx(0.6075, abs=1e-4) and hi == pytest.approx(1.0)


# -- L4: item clock --------------------------------------------------------------------------


def test_item_clock_flags_behind_when_the_next_item_is_not_owned_past_its_time():
    from stratejaiz.advise.items import item_clock

    timing = pl.DataFrame(
        {
            "champion": ["Azir"] * 2,
            "role": ["mid"] * 2,
            "item": ["Nashor's Tooth", "Rabadon's Deathcap"],
            "p50": [800.0, 1300.0],
            "share": [0.9, 0.7],
            "n": [100, 80],
        }
    )
    ctx = FakeCtx(
        item_timing=timing,
        gold_curves=pl.DataFrame({"role": ["mid"], "t": [960], "gold_per_min": [400.0]}),
    )
    ctx.engine = SimpleNamespace(
        static_items=pl.DataFrame(
            {"name": ["Nashor's Tooth", "Rabadon's Deathcap"], "cost": [3000, 3600]}
        )
    )
    late = item_clock(ctx, "Azir", "mid", None, 1000, 500, owned=[])
    assert late["next_item"]["item"] == "Nashor's Tooth"
    assert late["next_item"]["status"] == "behind"
    done = item_clock(ctx, "Azir", "mid", None, 1000, 500, owned=["Nashor's Tooth"])
    assert done["next_item"]["item"] == "Rabadon's Deathcap"
    assert done["next_item"]["status"] == "on track"
    assert item_clock(ctx, "Azir", "mid", None, 1000, 500)["next_item"]["status"] == "on track"


# -- L5: shrink priors with a patch filter --------------------------------------------------


def test_role_prior_on_a_patch_with_one_game_stays_near_the_all_patch_rate():
    from stratejaiz.advise.team_champions import role_base_rates

    trc = pl.DataFrame(
        {
            "team_id": ["A", "B", "A"],
            "patch": ["15.1", "15.1", "16.1"],
            "role": ["mid", "mid", "mid"],
            "champion": ["Azir", "Azir", "Azir"],
            "picks": [30, 29, 1],
            "wins": [18, 12, 1],
        }
    )
    ctx = FakeCtx(team_role_champions=trc)
    one = role_base_rates(ctx, "16.1").row(0, named=True)
    overall = 31 / 60
    assert one["base_wr"] == pytest.approx((1 + 10 * overall) / 11)  # not 1.0
    assert role_base_rates(ctx, None).row(0, named=True)["base_wr"] == pytest.approx(overall)


# -- H4 / H5: draft coach --------------------------------------------------------------------


def test_coach_usual_share_can_read_the_roles_full_record(monkeypatch):
    from stratejaiz.advise import draft_coach

    rows = [
        {"role": "top", "champion": c, "games": g, "wins": g // 2, "score": s}
        for c, g, s in (("Rumble", 30, 70.0), ("Gnar", 25, 65.0), ("Jax", 20, 60.0))
    ] + [{"role": "top", "champion": "K'Sante", "games": 14, "wins": 6, "score": 50.0}]
    monkeypatch.setattr(draft_coach, "scored", lambda *a: rows)
    monkeypatch.setattr(draft_coach, "org_report", lambda *a: {"record": {"games": 120}})
    top3 = draft_coach._their_usual(FakeCtx(), "B", None, ["top"], set())
    full = draft_coach._their_usual(FakeCtx(), "B", None, ["top"], set(), per_role=None)
    assert "K'Sante" not in {u["champion"] for u in top3}
    ksante = next(u for u in full if u["champion"] == "K'Sante")
    assert ksante["share"] == pytest.approx(14 / 120, abs=1e-4)  # 12%, not 0%: not rare


def test_coach_order_and_labels_follow_who_picks_first():
    from stratejaiz.advise.draft_coach import order_for, step_labels

    assert step_labels("blue") == ["B1", "R1", "R2", "B2", "B3", "R3", "R4", "B4", "B5", "R5"]
    assert step_labels("red") == ["R1", "B1", "B2", "R2", "R3", "B3", "B4", "R4", "R5", "B5"]
    assert order_for("blue", "red") == order_for("red", "blue")
    assert order_for("blue", "red")[:3] == ["theirs", "ours", "ours"]


# -- I14: win paths say how "best" is chosen ------------------------------------------------


def test_win_paths_say_best_is_the_win_chance_once_the_route_lands(monkeypatch):
    from stratejaiz.advise import win_paths

    def fake(ctx, ours, theirs, side, t, overrides):
        return {"start_wp": t / 2000, "line": {"steps": [], "value": 0.5}}

    monkeypatch.setattr(win_paths, "options_at", fake)
    out = win_paths.win_paths(FakeCtx(), "A", "B", "blue")
    assert out["best"] == "scaling" and "once the route lands" in out["best_basis"]
    assert "how often" in out["best_basis"]


# -- Real data (skipped without var/) --------------------------------------------------------

VAR = load_config(os.environ).var_dir
HAS_MODELS = (VAR / "models" / "metrics.json").exists() and (
    VAR / "gold" / "teams.parquet"
).exists()


@pytest.fixture(scope="module")
def real():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from stratejaiz.advise.context import load_context
    from stratejaiz.api.app import create_app
    from stratejaiz.config import Config

    ctx = load_context(VAR)
    app = create_app(ctx, Config(VAR.parent, VAR, None, False, False, None, None))
    teams = ctx.table("teams").sort("games", descending=True)["team_id"].to_list()[:2]
    return app, ctx, teams


def _comps(ctx):
    base = ctx.table("champ_role_baseline").sort("n", descending=True)
    ours, theirs = [], []
    for role in ("top", "jungle", "mid", "bot", "support"):
        names = base.filter(pl.col("role") == role)["champion"].to_list()[:2]
        ours.append({"role": role, "champion": names[0]})
        theirs.append({"role": role, "champion": names[1]})
    return ours, theirs


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_real_draft_chance_is_the_shared_composition_and_mirrors_between_teams(real):
    from stratejaiz.advise.draft_analysis import draft_score
    from stratejaiz.advise.draft_chance import combine

    _, ctx, (a, b) = real
    ours, theirs = _comps(ctx)
    blue = draft_score(ctx, a, b, "blue", ours, theirs, [])
    o = blue["overall"]
    counted = [r["lane"]["p_win"] for r in blue["roles"] if r["lane"] and r["lane"]["counted"]]
    assert o["win_chance"] == pytest.approx(combine(o["start_wp"], counted, o["p_even"]), abs=2e-4)
    covered = sum(
        1
        for r in blue["roles"]
        if r["lane"]
        and r["lane"]["counted"]
        and r["lane"]["p_fair"] >= ctx.settings.lane.cover_threshold
    )
    assert blue["coverage"]["covered"] == covered
    red = draft_score(ctx, b, a, "red", theirs, ours, [])
    assert o["win_chance"] + red["overall"]["win_chance"] == pytest.approx(1.0, abs=0.01)


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_real_coach_takes_first_pick_as_an_input(real):
    app, _, (a, b) = real
    body = {"our_team": a, "their_team": b, "side": "blue", "first_pick": "red"}
    status, _, raw = call(app, "POST", "/v1/draft/coach", body)
    out = json.loads(raw)
    assert status == 200, raw
    assert out["label"] == "R1" and out["who"] == "theirs" and out["first_pick"] == "red"
    assert out["labels"][:3] == ["R1", "B1", "B2"]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_real_coach_does_not_call_a_regular_pick_outside_their_top_three_rare(real):
    from stratejaiz.advise.draft_coach import draft_coach
    from stratejaiz.advise.usage import top_by_role

    _, ctx, (a, _) = real
    ids = {v: k for k, v in ctx.team_names.items()}
    fnatic = ids.get("Fnatic")
    if fnatic is None or fnatic == a:
        pytest.skip("named team not in this data")
    if "K'Sante" in {r["champion"] for r in top_by_role(ctx, fnatic, None, 3)["top"]}:
        pytest.skip("K'Sante is inside their top three on this build")
    seq = [
        {"who": "ours", "champion": "Azir", "role": "mid"},
        {"who": "theirs", "champion": "K'Sante", "role": "top"},
    ]
    out = draft_coach(ctx, a, fnatic, "blue", seq, [], None)
    # Fnatic top K'Sante is 14 of 120 games (12%): a regular pick, not drift (audit H4).
    assert out["drift"] is None


# -- H8 follow-up: options carry how far their matched states are ---------------------------


def test_option_output_carries_neighbour_distance_through_the_response_schema(monkeypatch):
    from stratejaiz.advise import planning
    from stratejaiz.api.schemas import DecisionOut
    from stratejaiz.planner.options import Option

    opt = Option("take dragon", 0.6, 0.05, (0.55, 0.65), 40, 0.3, 0.4321)
    fake_plan = SimpleNamespace(
        start_wp=0.55, principal=None, alternatives=[], branches={}, pruned=[]
    )
    monkeypatch.setattr(planning, "plan", lambda *a: fake_plan)
    monkeypatch.setattr(planning, "root_options", lambda *a: [opt])
    monkeypatch.setattr(planning, "reply_outcomes", lambda *a: {})
    monkeypatch.setattr(planning, "_fail", lambda *a: None)
    monkeypatch.setattr(planning, "_line", lambda line: {"steps": [], "value": 0.55})
    ctx = SimpleNamespace(cache={}, engine=None)
    out = planning.options_at(ctx, "A", "B", "blue", 900)
    assert out["options"][0]["neighbour_distance"] == 0.432
    wire = DecisionOut.model_validate(out).model_dump()
    assert wire["options"][0]["neighbour_distance"] == 0.432


def test_snowball_rate_is_the_raw_record_when_raw_counts_exist():
    """D-157: rate = wins / games led, so it matches its n (Fnatic-like: 22 of 24 games led)."""
    from stratejaiz.advise.snowball import parts

    row = {
        "lead_conversion": 0.998,  # patch-weighted value stored in gold
        "comeback_rate": 0.2,
        "lead15_games": 24,
        "lead15_wins": 22,
        "behind15_games": 25,
        "behind15_wins": 4,
        "n": 120,
    }
    got = parts(row)
    assert got["lead"]["rate"] == 22 / 24 and got["lead"]["n"] == 24
    assert got["behind"]["rate"] == 4 / 25 and got["behind"]["n"] == 25
    old = parts({"lead_conversion": 0.8, "comeback_rate": 0.1, "n": 50})  # gold without counts
    assert old["lead"]["rate"] == 0.8 and old["lead"]["n"] == 50
