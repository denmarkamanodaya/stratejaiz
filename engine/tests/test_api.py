"""API and advice tests (P7 exit). Synthetic where possible; latency and payload checks run on the
real artefacts in var/ when present (they assert sizes and counts, never print rows)."""

import json
import os
import statistics
import time
from pathlib import Path
from typing import ClassVar

import polars as pl
import pytest

from asgi_client import call
from stratejaiz.advise.context import AdviceError
from stratejaiz.advise.match import check_match_inputs
from stratejaiz.advise.scout import locked_set
from stratejaiz.api import auth
from stratejaiz.api.app import create_app
from stratejaiz.config import Config, load_config

SECRET = "test-secret-not-real"
HASH = auth.hash_password("correct horse battery", iterations=1000)


def _config(auth_on: bool) -> Config:
    return Config(
        Path("."),
        Path("var"),
        None,
        False,
        auth_on,
        HASH if auth_on else None,
        SECRET if auth_on else None,
    )


class FakeContext:
    """Just enough context for routes that fail before any table lookup."""

    champions: ClassVar[set[str]] = {
        "Azir",
        "Vi",
        "Ahri",
        "Rell",
        "Jinx",
        "Gnar",
        "Lee Sin",
        "Orianna",
        "Kalista",
        "Rumble",
    }
    team_names: ClassVar[dict[str, str]] = {"A": "Team A", "B": "Team B"}

    def check_team(self, team_id: str) -> None:
        if team_id not in self.team_names:
            raise AdviceError("UNKNOWN_TEAM", f"unknown team id: {team_id}")

    def check_champion(self, name: str) -> None:
        if name not in self.champions:
            raise AdviceError("UNKNOWN_CHAMPION", f"unknown champion: {name}")


OURS = [
    {"role": "top", "champion": "Gnar"},
    {"role": "jungle", "champion": "Vi"},
    {"role": "mid", "champion": "Azir"},
    {"role": "bot", "champion": "Jinx"},
    {"role": "support", "champion": "Rell"},
]
THEIRS = [
    {"role": "top", "champion": "Rumble"},
    {"role": "jungle", "champion": "Lee Sin"},
    {"role": "mid", "champion": "Orianna"},
    {"role": "bot", "champion": "Kalista"},
    {"role": "support", "champion": "Ahri"},
]


def test_requests_without_the_session_cookie_get_401_when_auth_is_on():
    app = create_app(FakeContext(), _config(True))

    status, _, body = call(app, "POST", "/v1/scout", {"team": "A"})

    assert status == 401
    assert json.loads(body)["error"]["code"] == "UNAUTHORIZED"
    assert call(app, "GET", "/healthz")[0] == 200
    assert call(app, "GET", "/")[0] == 303  # pages redirect to the login form


def test_login_sets_a_signed_cookie_and_wrong_passwords_are_refused():
    app = create_app(FakeContext(), _config(True))

    bad = call(app, "POST", "/v1/login", {"password": "nope"})
    good = call(app, "POST", "/v1/login", {"password": "correct horse battery"})

    assert bad[0] == 401
    assert good[0] == 200
    cookie = good[1]["set-cookie"]
    assert "httponly" in cookie.lower() and auth.COOKIE in cookie
    value = cookie.split(";")[0].split("=", 1)[1]
    assert auth.valid_session(value, SECRET)
    assert not auth.valid_session(value, "other-secret")
    assert not auth.valid_session(value, SECRET, now=time.time() + auth.SESSION_S + 10)


def test_password_hash_round_trip_and_malformed_hashes_never_match():
    assert auth.verify_password("correct horse battery", HASH)
    assert not auth.verify_password("correct horse batterY", HASH)
    assert not auth.verify_password("x", "plaintext")


def test_unknown_team_returns_the_error_envelope():
    app = create_app(FakeContext(), _config(False))

    status, _, body = call(
        app,
        "POST",
        "/v1/match/timeline",
        {"our_team": "A", "their_team": "Z", "ours": OURS, "theirs": THEIRS},
    )

    assert status == 422
    assert json.loads(body)["error"]["code"] == "UNKNOWN_TEAM"


def test_bad_request_shape_returns_the_error_envelope():
    app = create_app(FakeContext(), _config(False))

    status, _, body = call(
        app,
        "POST",
        "/v1/match/prep",
        {"our_team": "A", "their_team": "B", "ours": OURS[:4], "theirs": THEIRS},
    )

    assert status == 422
    assert json.loads(body)["error"]["code"] == "BAD_REQUEST"


def test_fearless_locks_from_a_three_game_series_block_reuse():
    series = [["Azir", "Lee Sin"], ["Orianna", "Kalista"]]  # games 1 and 2

    assert locked_set(series) == ["Azir", "Kalista", "Lee Sin", "Orianna"]
    with pytest.raises(AdviceError) as err:
        check_match_inputs(FakeContext(), "A", "B", OURS, THEIRS, series)
    assert err.value.code == "FEARLESS_LOCKED"
    assert "Azir" in str(err.value)


VAR = load_config(os.environ).var_dir
HAS_MODELS = (VAR / "models" / "metrics.json").exists() and (
    VAR / "gold" / "teams.parquet"
).exists()


@pytest.fixture(scope="module")
def real_app():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from stratejaiz.advise.context import load_context

    ctx = load_context(VAR)
    teams = ctx.table("teams").sort("games", descending=True)["team_id"].to_list()[:2]
    return create_app(ctx, _config(False)), ctx, teams


def _real_comps(ctx):
    base = ctx.table("champ_role_baseline").sort("n", descending=True)
    picks = {}
    for role in ("top", "jungle", "mid", "bot", "support"):
        names = base.filter(base["role"] == role)["champion"].to_list()
        picks[role] = names[:2]
    ours = [{"role": r, "champion": c[0]} for r, c in picks.items()]
    theirs = [{"role": r, "champion": c[1]} for r, c in picks.items()]
    return ours, theirs


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_draft_board_never_suggests_locked_champions(real_app):
    app, ctx, (a, b) = real_app
    pools = (
        ctx.table("player_pools").sort("n", descending=True)["champion"].unique(maintain_order=True)
    )
    series = [pools[:3].to_list(), pools[3:6].to_list()]

    status, _, body = call(
        app,
        "POST",
        "/v1/draft/board",
        {"our_team": a, "their_team": b, "series_picks": series, "game_number": 3},
    )

    board = json.loads(body)
    locked = set(series[0] + series[1])
    suggested = {c["champion"] for pool in board["their_pools"].values() for c in pool["comfort"]}
    suggested |= {b_["champion"] for b_ in board["ban_suggestions"]}
    suggested |= {c["champion"] for pool in board["our_pools"].values() for c in pool}
    assert status == 200
    assert not suggested & locked
    counters = json.loads(
        call(
            app, "POST", "/v1/counter", {"role": "mid", "enemy": pools[0], "locked": sorted(locked)}
        )[2]
    )
    assert not {c["champion"] for c in counters} & locked


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_draft_pick_options_skip_locked_and_this_games_champions_and_carry_n(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    mids = (
        ctx.table("champ_role_baseline")
        .filter(pl.col("role") == "mid")
        .sort("n", descending=True)["champion"]
        .to_list()
    )
    series = [[mids[2]]]
    current = {"ours": [ours[0]], "theirs": [theirs[2]], "bans": [mids[3], mids[4]]}

    status, _, body = call(
        app,
        "POST",
        "/v1/draft/board",
        {
            "our_team": a,
            "their_team": b,
            "series_picks": series,
            "game_number": 2,
            "current": current,
            "pick_role": "mid",
        },
    )

    board = json.loads(body)
    blocked = {mids[2], mids[3], mids[4], ours[0]["champion"], theirs[2]["champion"]}
    picks = board["pick_suggestions"]
    shown = {p["champion"] for p in picks} | {x["champion"] for x in board["ban_suggestions"]}
    assert status == 200
    assert picks and all(p["vs"] == theirs[2]["champion"] and "n" in p for p in picks)
    assert not shown & blocked
    assert set(board["unavailable"]) == blocked - {mids[2]}


def test_draft_board_refuses_an_unknown_banned_champion():
    app = create_app(FakeContext(), _config(False))
    status, _, body = call(
        app,
        "POST",
        "/v1/draft/board",
        {"our_team": "A", "their_team": "B", "current": {"bans": ["Not A Champion"]}},
    )

    assert status == 422
    assert json.loads(body)["error"]["code"] == "UNKNOWN_CHAMPION"


def _has_n(node, path="$"):
    """Every dict that carries a data value (p50, p, p_win, share, dwp, depth) also carries n."""
    missing = []
    if isinstance(node, dict):
        if any(k in node for k in ("p50", "p_win", "dwp", "depth")) and "n" not in node:
            missing.append(path)
        for k, v in node.items():
            missing += _has_n(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            missing += _has_n(v, f"{path}[{i}]")
    return missing


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_timeline_payload_is_under_1mb_and_every_guidance_field_carries_n(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)

    status, _, body = call(
        app,
        "POST",
        "/v1/match/timeline",
        {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs},
    )

    out = json.loads(body)
    assert status == 200
    assert len(out["frames"]) == 71
    assert len(body) < 1_000_000
    assert _has_n(out["frames"]) == []


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
@pytest.mark.parametrize(
    ("path", "budget_ms"),
    [("/v1/match/timeline", 300), ("/v1/match/prep", 1000), ("/v1/match/decision", 300)],
)
def test_main_endpoints_meet_their_p95_budget(real_app, path, budget_ms):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    if path.endswith("decision"):
        body["t"] = 900
    times = []
    for _ in range(30):
        start = time.perf_counter()
        status = call(app, "POST", path, body)[0]
        times.append((time.perf_counter() - start) * 1000)
        assert status == 200
    p95 = statistics.quantiles(times, n=20)[18]
    assert p95 < budget_ms, f"{path} p95 {p95:.0f} ms"


def test_bundle_guard_refuses_raw_data_and_allows_source_modules(tmp_path):
    from stratejaiz.deploy import _forbidden

    bundle = tmp_path
    ok = [
        bundle / "engine/src/stratejaiz/model/silver.py",
        bundle / "var/gold/matchups.parquet",
        bundle / "var/models/m1.pkl",
    ]
    bad = [
        bundle / "var/silver/games.parquet",
        bundle / "var/bronze/events/1.parquet",
        bundle / "x/events_1_grid.jsonl.zst",
        bundle / ".env",
        bundle / "meta/games.csv",
    ]

    assert not any(_forbidden(bundle, p) for p in ok)
    assert all(_forbidden(bundle, p) for p in bad)


def test_scrambled_ids_keep_row_alignment_and_hide_the_originals(tmp_path):
    import polars as pl

    from stratejaiz.deploy import scramble_ids

    rows = pl.DataFrame({"game_id": ["G1", "G1", "G2"], "series_id": ["S1", "S1", "S1"],
                         "team_id": ["A", "B", "A"], "enemy_id": ["B", "A", "B"],
                         "t": [0, 0, 0], "label": [1, 0, 1]})  # fmt: skip
    labels = pl.DataFrame(
        {"row": [0, 1, 2], "series_id": ["S1", "S1", "S1"], "dwp": [0.1, -0.1, 0.0]}
    )
    rows.write_parquet(tmp_path / "m3_rows.parquet")
    labels.write_parquet(tmp_path / "m4_labels.parquet")

    counts = scramble_ids(tmp_path)

    new_rows = pl.read_parquet(tmp_path / "m3_rows.parquet")
    new_labels = pl.read_parquet(tmp_path / "m4_labels.parquet")
    assert counts == {"game_id": 2, "series_id": 1}
    assert not set(new_rows["game_id"]) & {"G1", "G2"}
    assert new_rows["game_id"][0] == new_rows["game_id"][1] != new_rows["game_id"][2]
    assert new_labels["series_id"].to_list() == [new_rows["series_id"][0]] * 3
    assert new_rows["team_id"].to_list() == ["A", "B", "A"]


def test_session_cookie_is_secure_only_behind_https():
    app = create_app(FakeContext(), _config(True))
    body = {"password": "correct horse battery"}

    plain = call(app, "POST", "/v1/login", body)[1]["set-cookie"].lower()
    https = {"X-Forwarded-Proto": "https"}
    proxied = call(app, "POST", "/v1/login", body, https)[1]["set-cookie"].lower()

    assert "secure" not in plain
    assert "secure" in proxied


def test_icons_are_served_under_dd_and_gated_when_auth_is_on(tmp_path):
    (tmp_path / "champion").mkdir()
    (tmp_path / "champion" / "Azir.png").write_bytes(b"\x89PNG fake")
    open_app = create_app(FakeContext(), _config(False), image_dir=tmp_path)
    gated_app = create_app(FakeContext(), _config(True), image_dir=tmp_path)

    status, _, body = call(open_app, "GET", "/dd/champion/Azir.png")
    gated_status, _, _ = call(gated_app, "GET", "/dd/champion/Azir.png")

    assert status == 200 and body.startswith(b"\x89PNG")
    assert gated_status == 303  # non-API paths redirect to /login


def test_meta_lists_champion_and_item_images(real_app):
    app, _, _ = real_app
    status, _, body = call(app, "GET", "/v1/meta")
    meta = json.loads(body)

    assert status == 200
    assert meta["champion_images"]["Azir"]["square"] == "Azir.png"
    assert meta["champion_images"]["Azir"]["ultimate"]
    assert all(v.endswith(".png") for v in meta["item_images"].values())
    assert meta["minimap"] == "map/map11.png"


def test_image_dir_prefers_the_bundle_copy_then_the_newest_cache(tmp_path):
    from stratejaiz.deploy import image_dir

    for v in ("16.9.1", "16.17.1"):
        (tmp_path / "ddragon" / v / "img").mkdir(parents=True)
    assert image_dir(tmp_path) == tmp_path / "ddragon" / "16.17.1" / "img"
    (tmp_path / "images").mkdir()
    assert image_dir(tmp_path) == tmp_path / "images"


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_override_curve_is_the_neighbours_win_share_from_the_override_minute(real_app):
    from stratejaiz.advise.state import state_vector

    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {
        "our_team": a,
        "their_team": b,
        "ours": ours,
        "theirs": theirs,
        "side": "blue",
        "override_t": 900,
        "overrides": {"gold_diff": 0},
    }
    eng = ctx.engine
    rows, _ = eng.index.query(state_vector(900, "blue", {"gold_diff": 0}), 900, k=50)
    won = round(sum(float(eng.label[r]) for r in rows) / len(rows), 4)

    status, _, raw = call(app, "POST", "/v1/match/timeline", body)

    after = [f["wp"] for f in json.loads(raw)["frames"] if f["t"] >= 900]
    assert status == 200
    assert {w["p"] for w in after} == {won}
    assert all(w["basis"] == "similar pro games" and w["n"] == 50 for w in after)


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_prep_export_carries_the_game_number_and_refuses_locked_champions(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    comp = lambda picks: ",".join(f"{p['role']}:{p['champion']}" for p in picks)  # noqa: E731
    base = f"/v1/export/prep.md?our_team={a}&their_team={b}&ours={comp(ours)}&theirs={comp(theirs)}"

    status, _, md = call(app, "GET", base.replace(" ", "%20") + "&game_number=3")
    locked_status, _, _ = call(
        app, "GET", (base + f"&game_number=2&locked={ours[0]['champion']}").replace(" ", "%20")
    )

    assert status == 200
    assert "game 3" in md.decode()
    assert locked_status == 422


def test_html_pages_are_never_served_from_a_stale_cache(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>")
    app = create_app(FakeContext(), _config(False), web_dist=tmp_path)

    _, page_headers, _ = call(app, "GET", "/")
    _, api_headers, _ = call(app, "GET", "/healthz")

    assert page_headers.get("cache-control") == "no-cache"
    assert "cache-control" not in api_headers


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_champion_stats_rates_add_up_and_a_patch_filter_narrows_them(real_app):
    app, _, _ = real_app

    status, _, raw = call(app, "GET", "/v1/champions")
    full = json.loads(raw)
    patch = full["patches"][0]
    one = json.loads(call(app, "GET", f"/v1/champions?patch={patch}")[2])
    bad_status, _, bad = call(app, "GET", "/v1/champions?patch=0.0")

    picks = sum(r["picks"] for r in full["rows"])
    assert status == 200
    assert picks == 10 * full["games"]  # ten picks per game
    assert all(
        r["presence"] == round((r["picks"] + r["bans"]) / full["games"], 4) for r in full["rows"]
    )
    assert all(r["low_data"] == (r["picks"] < 10) for r in full["rows"])
    assert 0 < one["games"] < full["games"] and one["patch"] == patch
    assert bad_status == 422 and json.loads(bad)["error"]["code"] == "UNKNOWN_PATCH"


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_champion_teams_sum_to_the_champions_picks_and_shrink_small_records(real_app):
    app, _, _ = real_app
    full = json.loads(call(app, "GET", "/v1/champions")[2])
    top = next(r for r in full["rows"] if " " not in r["champion"])  # test client keeps %20 raw

    status, _, raw = call(app, "GET", f"/v1/champions/{top['champion']}/teams")
    teams = json.loads(raw)
    unknown = call(app, "GET", "/v1/champions/NotAChampion/teams")[0]

    assert status == 200
    assert sum(r["picks"] for r in teams["rows"]) == top["picks"] == teams["games"]
    for r in teams["rows"]:
        expected = (r["wins"] + 10 * teams["base_wr"]) / (r["picks"] + 10)
        assert r["shrunk_wr"] == pytest.approx(expected, abs=1e-3)
        assert r["low_data"] == (r["picks"] < 10)
    assert unknown == 422


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_ban_options_carry_the_opponents_record_and_skip_locked_signatures(real_app):
    from stratejaiz.advise.team_champions import signature_picks

    app, ctx, (a, b) = real_app
    signatures = signature_picks(ctx, b, set(), drop_locked=False)
    locked = [s["champion"] for s in signatures[:3]]

    board = json.loads(
        call(
            app,
            "POST",
            "/v1/draft/board",
            {"our_team": a, "their_team": b, "series_picks": [locked], "game_number": 2},
        )[2]
    )
    scout = json.loads(call(app, "POST", "/v1/scout", {"team": b})[2])

    assert signatures, "the opponent has signature picks in the real data"
    assert not {x["champion"] for x in board["ban_suggestions"]} & set(locked)
    assert all("team_picks" in x and "team_low_data" in x for x in board["ban_suggestions"])
    assert [s["champion"] for s in scout["signature_picks"]] == [s["champion"] for s in signatures]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_org_report_lists_every_opponent_and_a_patch_narrows_the_record(real_app):
    app, ctx, (a, _) = real_app

    status, _, raw = call(app, "GET", f"/v1/orgs/{a}")
    org = json.loads(raw)
    patch = org["patches"][0]
    one = json.loads(call(app, "GET", f"/v1/orgs/{a}?patch={patch}")[2])
    bad = call(app, "GET", f"/v1/orgs/{a}?patch=0.0")[0]
    unknown = call(app, "GET", "/v1/orgs/nope")[0]

    opponents = ctx.table("org_matchups").filter(pl.col("team_id") == a)["opp_id"].n_unique()
    assert status == 200
    assert org["record"]["games"] == sum(h["games"] for h in org["head_to_head"])
    assert len(org["head_to_head"]) == opponents
    assert org["record"]["wins"] + org["record"]["losses"] == org["record"]["games"]
    assert 0 < one["record"]["games"] < org["record"]["games"] and one["identity"] is None
    assert bad == 422 and unknown == 422


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_matchup_detail_champions_never_exceed_the_matchup_games(real_app):
    app, _, (a, _) = real_app
    org = json.loads(call(app, "GET", f"/v1/orgs/{a}")[2])
    opp = org["head_to_head"][0]

    status, _, raw = call(app, "GET", f"/v1/orgs/{a}/h2h/{opp['opp_id']}")
    detail = json.loads(raw)

    assert status == 200
    assert detail["summary"]["games"] == opp["games"]
    assert sum(p["games"] for p in detail["per_patch"]) <= opp["games"]
    assert all(
        c["picks"] <= opp["games"] for c in detail["our_champions"] + detail["their_champions"]
    )


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_draft_playbook_has_usual_picks_with_items_and_every_play_carries_n(real_app):
    app, _, (_, b) = real_app

    status, _, raw = call(app, "GET", f"/v1/draft/playbook?team={b}")
    pb = json.loads(raw)
    patch = pb["patches"][0]
    one = json.loads(call(app, "GET", f"/v1/draft/playbook?team={b}&patch={patch}")[2])

    assert status == 200
    assert [r["role"] for r in pb["roles"]] == ["top", "jungle", "mid", "bot", "support"]
    assert all(
        len(r["champions"]) <= 3 and all("picks" in c for c in r["champions"]) for r in pb["roles"]
    )
    assert all("n" in p and "low_data" in p for p in pb["plays"])
    assert one["form"]["games"] < pb["form"]["games"]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_draft_score_matches_match_prep_and_never_answers_with_locked_champions(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    locked_answer = json.loads(
        call(
            app,
            "POST",
            "/v1/draft/score",
            {"our_team": a, "their_team": b, "ours": ours[:2], "theirs": theirs[:2]},
        )[2]
    )["roles"][0]["answer"]["champion"]

    full = json.loads(
        call(
            app,
            "POST",
            "/v1/draft/score",
            {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs},
        )[2]
    )
    prep = json.loads(
        call(
            app,
            "POST",
            "/v1/match/prep",
            {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs},
        )[2]
    )
    empty = json.loads(call(app, "POST", "/v1/draft/score", {"our_team": a, "their_team": b})[2])
    locked = json.loads(
        call(
            app,
            "POST",
            "/v1/draft/score",
            {
                "our_team": a,
                "their_team": b,
                "ours": ours[:2],
                "theirs": theirs[:2],
                "series_picks": [[locked_answer]],
            },
        )[2]
    )

    verdict = prep["verdict"]
    assert full["overall"]["win_chance"] == pytest.approx(
        verdict["start_wp"] + verdict["lane_edge"], abs=1e-3
    )
    assert empty["overall"]["n_lanes"] == 0 and empty["coverage"]["n"] == 0
    assert empty["overall"]["win_chance"] == empty["overall"]["start_wp"]
    answers = {r["answer"]["champion"] for r in locked["roles"] if r["answer"]}
    assert locked_answer not in answers
    for r in full["roles"]:
        c = r["comfort"]
        if c:
            band = (
                "high"
                if c["games"] >= 10 and (c["win_rate"] or 0) >= 0.5
                else "medium"
                if c["games"] >= 3
                else "low"
            )
            assert c["level"] == band


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_draft_score_counts_only_lanes_with_ten_games_and_flags_off_role_picks(real_app):
    app, _, (a, b) = real_app
    # Off-role pairings with no pro games between them (the owner's stale test draft, D-105).
    ours = [
        {"role": "top", "champion": "Olaf"},
        {"role": "jungle", "champion": "Kindred"},
        {"role": "mid", "champion": "Aurora"},
        {"role": "bot", "champion": "Rek'Sai"},
        {"role": "support", "champion": "Aatrox"},
    ]
    theirs = [
        {"role": "top", "champion": "Senna"},
        {"role": "jungle", "champion": "Corki"},
        {"role": "mid", "champion": "Locke"},
        {"role": "bot", "champion": "Miss Fortune"},
        {"role": "support", "champion": "Yuumi"},
    ]

    status, _, raw = call(
        app,
        "POST",
        "/v1/draft/score",
        {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs},
    )
    score = json.loads(raw)

    o = score["overall"]
    assert status == 200
    assert o["n_lanes_shown"] == 5 and o["n_lanes"] == 0
    assert o["win_chance"] == o["start_wp"]  # nothing without a basis moves the estimate
    assert all(not r["lane"]["counted"] for r in score["roles"])
    by_role = {r["role"]: r for r in score["roles"]}
    assert by_role["bot"]["ours_role_games"] < 10 and by_role["jungle"]["theirs_role_games"] < 10
    assert all(r["answer"] is None or r["answer"]["n"] >= 10 for r in score["roles"])


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_likely_lineup_is_unique_skips_blocked_and_respects_min_games(real_app):
    app, ctx, (_, b) = real_app
    first = json.loads(call(app, "GET", f"/v1/draft/lineup?team={b}")[2])
    picked = [r["champion"] for r in first["rows"] if r["champion"]]
    blocked = picked[0]

    status, _, raw = call(
        app, "GET", f"/v1/draft/lineup?team={b}&exclude={blocked.replace(' ', '%20')}"
    )
    second = json.loads(raw)

    champs = [r["champion"] for r in second["rows"] if r["champion"]]
    assert status == 200
    assert len(picked) == len(set(picked)) and len(champs) == len(set(champs))
    assert blocked not in champs
    assert all(r["games"] >= ctx.settings.usage.min_games for r in second["rows"] if r["champion"])


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_settings_preview_reorders_and_saving_changes_shrinkage(real_app, tmp_path):
    app, ctx, (_, b) = real_app
    base = {"weight_win_rate": 1.0, "prior_games": 10, "games_cap": 20, "min_games": 1}
    by_wr = json.loads(
        call(app, "POST", "/v1/settings/preview", {"settings": {"usage": base}, "team": b})[2]
    )
    by_games = json.loads(
        call(
            app,
            "POST",
            "/v1/settings/preview",
            {"settings": {"usage": {**base, "weight_win_rate": 0.0}}, "team": b},
        )[2]
    )
    bad = call(app, "PUT", "/v1/settings", {"usage": {**base, "weight_win_rate": 2}})[0]

    original_dir, original = ctx.var_dir, ctx.settings
    ctx.var_dir = tmp_path  # never touch the real var/settings.json
    try:
        from stratejaiz.advise.team_champions import team_records

        before = team_records(ctx).filter(pl.col("team_id") == b)["shrunk_wr"].to_list()
        saved = call(app, "PUT", "/v1/settings", {"usage": {**base, "prior_games": 40}})
        after = team_records(ctx).filter(pl.col("team_id") == b)["shrunk_wr"].to_list()
    finally:
        ctx.var_dir, ctx.settings = original_dir, original

    order = lambda p: [[c["champion"] for c in rows] for rows in p["roles"].values()]  # noqa: E731
    assert order(by_wr) != order(by_games)
    assert bad == 422
    assert saved[0] == 200 and (tmp_path / "settings.json").exists()
    assert before != after


def test_settings_are_read_only_on_the_hosted_demo():
    app = create_app(FakeContext(), _config(True))
    login = call(app, "POST", "/v1/login", {"password": "correct horse battery"})
    cookie = login[1].get("set-cookie", "").split(";")[0]

    status, _, body = call(
        app,
        "PUT",
        "/v1/settings",
        {"usage": {"weight_win_rate": 0.5, "prior_games": 10, "games_cap": 20, "min_games": 3}},
        headers={"cookie": cookie},
    )

    assert status == 403 and json.loads(body)["error"]["code"] == "SETTINGS_READ_ONLY"


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_thin_matchups_use_player_form_and_coverage_judges_our_actual_pick(real_app):
    app, ctx, _ = real_app
    rosters = ctx.table("org_rosters")
    their = rosters.filter(pl.col("player_name") == "Oscarinin").sort("games", descending=True)[
        "team_id"
    ][0]
    ours_team = rosters.filter(pl.col("player_name") == "Thanatos").sort("games", descending=True)[
        "team_id"
    ][0]
    ours = [{"role": "top", "champion": "Gnar"}, {"role": "bot", "champion": "Corki"}]
    theirs = [{"role": "top", "champion": "Rumble"}, {"role": "bot", "champion": "Kai'Sa"}]
    body = {"our_team": ours_team, "their_team": their, "ours": ours, "theirs": theirs}

    score = json.loads(call(app, "POST", "/v1/draft/score", body)[2])
    no_form = json.loads(
        call(
            app,
            "POST",
            "/v1/draft/score",
            {
                **body,
                "settings": {
                    "usage": ctx.settings.usage.model_dump(),
                    "lane": {**ctx.settings.lane.model_dump(), "form_prior_games": 0},
                },
            },
        )[2]
    )

    top = score["roles"][0]["lane"]
    assert top["n"] < 10 and top["counted"] and top["source"] == "form + matchup"
    assert top["basis_games"] >= 10
    assert not no_form["roles"][0]["lane"]["counted"]  # without form, 5 matchup games aren't enough
    # Coverage counts only lanes where our own pick is favoured, not where an answer exists;
    # favoured is judged against the side's even lane (p_fair, audit 2026-11-24 H1).
    favoured = sum(
        1
        for r in score["roles"]
        if r["lane"]
        and r["lane"]["counted"]
        and r["lane"]["p_fair"] >= ctx.settings.lane.cover_threshold
    )
    assert score["coverage"]["covered"] == favoured < score["coverage"]["n"]
    assert score["roles"][0]["their_comfort"]["picks"] >= 10


def test_game_plan_scenarios_move_the_decision_and_only_apply_from_their_clock():
    from stratejaiz.advise.game_plan import PHASES, SCENARIOS, decision_for

    laning, mid, late = PHASES
    assert decision_for(laning, SCENARIOS["plan"]) == (360, {})
    # A scenario inside the laning phase moves that decision to its clock and applies there.
    assert decision_for(laning, SCENARIOS["dragon_lost"]) == (420, {"dragons_enemy": 1})
    # One that starts later leaves laning alone and applies from its phase on.
    assert decision_for(laning, SCENARIOS["behind"]) == (360, {})
    assert decision_for(mid, SCENARIOS["behind"]) == (900, {"gold_diff": -1500})
    assert decision_for(late, SCENARIOS["first_blood_them"]) == (1560, {"kills_diff": -1})


def test_game_plan_lane_style_and_zone_words():
    from stratejaiz.advise.game_plan import lane_style, zone_label

    assert lane_style(0.58, True) == "push"
    assert lane_style(0.45, True) == "survive"
    assert lane_style(0.51, True) == "even"
    assert lane_style(0.70, False) == "even"  # no basis: never a push call
    assert zone_label("own_jungle_bot") == "their bot-side jungle"
    assert zone_label("enemy_jungle_top") == "our top-side jungle"
    assert zone_label("bot_river") == "bot river"


def test_game_plan_has_three_phases_with_n_and_matches_the_prep_estimate(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    status, _, raw = call(app, "POST", "/v1/match/plan", body)
    assert status == 200
    plan = json.loads(raw)
    prep = json.loads(call(app, "POST", "/v1/match/prep", body)[2])
    verdict = prep["verdict"]
    assert plan["estimate"]["wp"] == round(verdict["start_wp"] + verdict["lane_edge"], 4)
    assert [p["key"] for p in plan["phases"]] == ["laning", "mid", "late"]
    for phase in plan["phases"]:
        assert not phase["scenario_applied"]
        assert phase["options"] and all(o["n"] >= 0 for o in phase["options"])
        assert all(g["n"] > 0 for g in phase["gold"])
    assert len(plan["lanes"]) == 5 and all(
        ln["style"] in {"push", "even", "survive"} for ln in plan["lanes"]
    )
    for lane in plan["lanes"]:
        if lane["core"]:
            assert not {s["item"] for s in lane["situational"]} & set(lane["core"]["items"])
    assert plan["if_then"] and all(c["n"] > 0 for c in plan["if_then"])
    drops = [tm for p in plan["phases"] for tm in p["timings"] if tm["kind"] == "drop"]
    assert len(drops) <= 1 and all(tm["n"] > 0 and tm["lane"] != "other" for tm in drops)
    assert len(drops) == sum(1 for x in plan["story"] if x["kind"] == "drop")
    theirs = [c for c in plan["if_then"] if c["scope"] == "them"]
    assert theirs  # the opponent has won fights in the data
    assert [c["trigger"] for c in theirs] == ["their_fight_won", "their_ace"][: len(theirs)]
    assert plan["if_then"][: len(theirs)] == theirs  # their own cards come first
    assert all(c["dwp_mean"] is None and c["next"] for c in theirs)
    assert all(c["dwp_mean"] is not None for c in plan["if_then"] if c["scope"] == "league")
    # D-149: league cards carry when the trigger happens, win-after and n per follow-up, and
    # this opponent's share of the same follow-ups.
    for c in (c for c in plan["if_then"] if c["scope"] == "league"):
        p25, med, p75 = c["when"]
        assert 0 <= p25 <= med <= p75
        if c["trigger"].endswith("_before_10"):
            assert p75 < 600
        for x in c["next"]:
            assert x["n"] > 0 and 0 <= x["win_after"] <= 1
            assert (x["their_share"] is None) == (c["their_n"] == 0)
    barons = [x for x in plan["story"] if x["kind"] == "baron"]
    assert len(barons) == 1 and barons[0]["n"] > 0 and barons[0]["towers"] is not None

    behind = json.loads(call(app, "POST", "/v1/match/plan", {**body, "scenario": "behind"})[2])
    applied = [p["scenario_applied"] for p in behind["phases"]]
    assert applied == [False, True, True]
    assert behind["phases"][0]["options"] == plan["phases"][0]["options"]

    status, _, raw = call(app, "POST", "/v1/match/plan", {**body, "scenario": "nope"})
    assert status == 422 and json.loads(raw)["error"]["code"] == "UNKNOWN_SCENARIO"


def test_play_story_is_in_clock_order_inside_its_phase_and_carries_n(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    plan = json.loads(call(app, "POST", "/v1/match/plan", body)[2])
    beats, phases = plan["story"], {p["key"]: p for p in plan["phases"]}
    assert [x["t"] for x in beats] == sorted(x["t"] for x in beats)
    assert [x["phase"] for x in beats if x["kind"] == "phase"] == ["laning", "mid", "late"]
    for x in beats:
        ph = phases[x["phase"]]
        assert ph["from_s"] <= x["t"] <= ph["to_s"]
        if x["kind"] in {"decision", "line", "objective", "gank"}:
            assert x["n"] is not None
    decisions = [x for x in beats if x["kind"] == "decision"]
    assert [d["t"] for d in decisions] == [p["decision_s"] for p in plan["phases"] if p["options"]]
    assert all(d["action"] == phases[d["phase"]]["options"][0]["action"] for d in decisions)
    assert len(plan["spike_curve"]) > 30


def test_strong_into_reads_the_champion_side_and_lists_supported_pairs_first(real_app):
    app, ctx, _ = real_app
    champ = (
        ctx.table("champ_role_baseline")
        .filter(pl.col("role") == "top")
        .sort("n", descending=True)["champion"][0]
    )
    status, _, raw = call(app, "POST", "/v1/counter/into", {"role": "top", "champion": champ})
    assert status == 200
    rows = json.loads(raw)
    assert rows and all(r["ours"] == champ and r["theirs"] == r["champion"] for r in rows)
    assert champ not in {r["champion"] for r in rows}
    flags = [r["low_data"] for r in rows]
    assert flags == sorted(flags)
    supported = [r["p_win"] for r in rows if not r["low_data"]]
    assert supported == sorted(supported, reverse=True)
    status, _, raw = call(app, "POST", "/v1/counter/into", {"role": "top", "champion": "Nobody"})
    assert status == 422


def test_vision_shares_add_up_red_mirrors_blue_and_gaps_follow_the_rule(real_app):
    from stratejaiz.advise.vision import GAP_LEAGUE_SHARE, GAP_RATIO

    app, _ctx, (a, _) = real_app
    blue = json.loads(call(app, "GET", f"/v1/vision/{a}?side=blue")[2])
    red = json.loads(call(app, "GET", f"/v1/vision/{a}?side=red")[2])
    assert [p["phase"] for p in blue["phases"]] == ["laning", "mid", "late"]
    for pb, pr in zip(blue["phases"], red["phases"], strict=True):
        assert pb["team"]["wards"] > 0 and pb["team"]["games"] > 0
        assert sum(h["share"] for h in pb["hexes"]) <= 1.0001
        # Red is the lane-keeping mirror of blue: (x, y) -> (MAP_MAX - y, MAP_MAX - x) (H7).
        assert {(14800 - h["y"], 14800 - h["x"]) for h in pb["hexes"]} == {
            (h["x"], h["y"]) for h in pr["hexes"]
        }
        for g in pb["gaps"]:
            assert (
                g["league_share"] >= GAP_LEAGUE_SHARE and g["share"] < g["league_share"] * GAP_RATIO
            )
    assert [r["role"] for r in blue["roles"]] == ["top", "jungle", "mid", "bot", "support"]
    assert call(app, "GET", "/v1/vision/nope")[0] == 422


def test_vision_tables_count_every_control_ward_once():
    import polars as pl

    from stratejaiz.stats.vision import LEAGUE

    var = Path(os.environ.get("STRATEJAIZ_VAR", "var"))
    if not (var / "gold" / "ward_summary.parquet").exists():
        pytest.skip("needs var/gold")
    s = pl.read_parquet(var / "gold" / "ward_summary.parquet")
    h = pl.read_parquet(var / "gold" / "ward_hexes.parquet")
    for team in (LEAGUE, s.filter(pl.col("team_id") != LEAGUE)["team_id"][0]):
        assert (
            s.filter(pl.col("team_id") == team)["wards"].sum()
            == h.filter(pl.col("team_id") == team)["wards"].sum()
        )
    league = s.filter(pl.col("team_id") == LEAGUE)["wards"].sum()
    teams = s.filter(pl.col("team_id") != LEAGUE)["wards"].sum()
    assert league == teams


def test_dragons_shares_add_up_and_red_mirrors_herald_drops(real_app):
    app, ctx, (a, _) = real_app
    rule = ctx.settings.dragons
    blue = json.loads(call(app, "GET", f"/v1/dragons/{a}?side=blue")[2])
    red = json.loads(call(app, "GET", f"/v1/dragons/{a}?side=red")[2])
    for e in blue["elements"]:
        assert 0 <= e["taken"] <= e["drakes"] and e["soul_wins"] <= e["soul_games"]
    assert sum(e["soul_games"] for e in blue["elements"]) == blue["summary"]["soul_games"]
    shares = {e["element"]: e["share"] for e in blue["elements"]}
    assert all(shares[x] >= rule.fight_for for x in blue["fight_for"])
    assert all(shares[x] <= rule.give_up for x in blue["give_up"])
    lanes = blue["herald"]["lanes"]
    assert sum(x["drops"] for x in lanes) == blue["herald"]["drops"]
    assert all(x["conversion"] is None for x in lanes if x["lane"] in {"river", "other"})
    assert {(14800 - p["y"], 14800 - p["x"]) for p in blue["herald"]["points"]} == {
        (p["x"], p["y"]) for p in red["herald"]["points"]
    }
    assert call(app, "GET", "/v1/dragons/nope")[0] == 422


def test_soul_goes_to_the_first_team_with_four_drakes_and_takes_the_third_drakes_element():
    import polars as pl

    from stratejaiz.stats.dragons import soul_games

    class S:
        games = pl.DataFrame(
            {
                "game_id": ["g"],
                "patch": ["16.1"],
                "blue_team_id": ["A"],
                "red_team_id": ["B"],
                "winner_team_id": ["A"],
            }
        )
        objectives = pl.DataFrame(
            {
                "game_id": ["g"] * 6,
                "clock_s": [400, 700, 1000, 1300, 1500, 1800],
                "team_id": ["B", "A", "A", "A", "B", "A"],
                "objective": ["dragon"] * 6,
                "subtype": ["Ocean", "Cloud", "Infernal", "Infernal", "Infernal", "Infernal"],
            }
        )

    soul = soul_games(S())
    assert soul.to_dicts() == [
        {"game_id": "g", "team_id": "A", "soul_s": 1800, "element": "Infernal", "won": True}
    ]


def test_fights_report_is_consistent_and_red_mirrors_fight_areas(real_app):
    app, _ctx, (a, _) = real_app
    blue = json.loads(call(app, "GET", f"/v1/fights/{a}?side=blue")[2])
    red = json.loads(call(app, "GET", f"/v1/fights/{a}?side=red")[2])
    for p in blue["phases"]:
        assert p["wins"] + p["losses"] <= p["fights"]
        if p["win_share"] is not None:
            assert abs(p["win_share"] - p["wins"] / (p["wins"] + p["losses"])) < 1e-3
        assert p["league_win_share"] == 0.5  # every decided fight is one win and one loss
    for f in (blue["after_win"], blue["after_ace"]):
        assert sum(x["n"] for x in f["next"]) == f["n"]
    assert blue["after_ace"]["n"] <= blue["after_win"]["n"]
    assert 0 <= blue["took"]["ended_share"] <= 1
    assert {(14800 - h["y"], 14800 - h["x"]) for h in blue["hexes"]} == {
        (h["x"], h["y"]) for h in red["hexes"]
    }
    assert call(app, "GET", "/v1/fights/nope")[0] == 422


def test_kills_chain_into_one_fight_and_the_side_with_more_kills_wins():
    import polars as pl

    from stratejaiz.stats.fights import fights

    class S:
        games = pl.DataFrame(
            {"game_id": ["g"], "patch": ["16.1"], "blue_team_id": ["A"], "red_team_id": ["B"]}
        )
        kills = pl.DataFrame(
            {
                "game_id": ["g"] * 5,
                "clock_s": [1000, 1006, 1012, 1015, 1200],
                "killer_team_id": ["A", "A", "B", "A", "B"],
                "victim_id": ["b1", "b2", "a1", "b3", "a2"],
                "x": [7000.0, 7200.0, 7400.0, 7300.0, 2000.0],
                "y": [7000.0, 7100.0, 7300.0, 7200.0, 2000.0],
            }
        )

    per = fights(S()).sort("team_id")
    assert per.height == 2  # one fight seen by both teams; the lone 20:00 kill is not a fight
    a, b = per.to_dicts()
    assert (a["kills"], a["deaths"], a["won"]) == (3, 1, True)
    assert (b["kills"], b["deaths"], b["won"]) == (1, 3, False)


def test_player_duels_compare_with_the_role_average_and_standouts_follow_the_rule(real_app):
    from stratejaiz.advise.bench import STANDOUT

    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    out = json.loads(call(app, "POST", "/v1/match/players", body)[2])
    assert [d["role"] for d in out["duels"]] == ["top", "jungle", "mid", "bot", "support"]
    for d in out["duels"]:
        for side in (d["ours"], d["theirs"]):
            if not side:
                continue
            for m in side["metrics"]:
                if m["rel"] is not None:
                    assert abs(m["rel"] - (m["value"] - m["role_avg"]) / m["role_avg"]) < 1e-2
                if m["metric"] == "kp" and m["value"] is not None:
                    assert 0 <= m["value"] <= 1
    for s in out["standouts"]:
        assert abs(s["rel"]) >= STANDOUT and s["games"] >= 10
    assert sum(s["team"] == "theirs" for s in out["standouts"]) <= 2
    champ = json.loads(call(app, "POST", "/v1/match/players", {**body, "scope": "champion"})[2])
    for d_all, d_ch in zip(out["duels"], champ["duels"], strict=True):
        if d_all["theirs"] and d_ch["theirs"]:
            assert d_ch["theirs"]["games"] <= d_all["theirs"]["games"]


def test_role_average_counts_missing_neutral_kills_as_none():
    import polars as pl

    from stratejaiz.stats.bench import bench_table

    class S:
        games = pl.DataFrame({"game_id": ["g"], "patch": ["16.1"], "duration_s": [1800]})
        participants = pl.DataFrame(
            {
                "game_id": ["g", "g"],
                "team_id": ["A", "B"],
                "player_id": ["p1", "p2"],
                "role": ["bot", "bot"],
                "champion": ["Ashe", "Jinx"],
                "minion_kills": [270, 300],
                "neutral_kills": [None, 6],
                "total_gold": [13500, 15000],
                "damage_dealt": [1, 1],
                "damage_taken": [1, 1],
                "vision_score": [30, 36],
                "kills": [3, 5],
                "assists": [4, 2],
                "deaths": [2, 1],
            }
        )

    b = bench_table(S())
    avg = b.filter(pl.col("player_id") == "*", pl.col("champion") == "*").row(0, named=True)
    assert avg["cs"] == 576 and avg["minutes"] == 60  # 270 + 0 + 300 + 6 over two 30-min games


def test_insight_score_weighs_the_gap_by_how_many_games_back_it():
    from stratejaiz.advise.insights import score_of

    big_thin = score_of(0.80, 0.50, 5, 10.0, 0.10)
    big_solid = score_of(0.80, 0.50, 100, 10.0, 0.10)
    small_solid = score_of(0.53, 0.50, 100, 10.0, 0.10)
    assert big_thin["effect"] == big_solid["effect"] == 3.0
    assert big_solid["score"] > big_thin["score"]  # same gap, more games: ranks higher
    assert big_solid["score"] > small_solid["score"]  # same games, bigger gap: ranks higher
    assert abs(big_thin["confidence"] - 5 / 15) < 1e-3


def test_rank_keeps_the_best_five_with_at_most_two_of_a_kind():
    from stratejaiz.advise.insights import rank

    items = [
        {"kind": k, "score": s, "low_data": False}
        for k, s in [("a", 9), ("a", 8), ("a", 7), ("b", 6), ("c", 5), ("d", 4), ("e", 3)]
    ]
    story, quiet = rank(items)
    assert [i["score"] for i in story] == [9, 8, 6, 5, 4]
    assert [i["score"] for i in quiet] == [7, 3]


def test_insights_endpoint_ranks_both_pages_and_every_card_has_evidence(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    for scope in ("opponent", "plan"):
        status, _, raw = call(app, "POST", "/v1/insights", {**body, "scope": scope})
        assert status == 200
        out = json.loads(raw)
        story, quiet = out["story"], out["quiet"]
        assert 1 <= len(story) <= 5
        scores = [i["score"] for i in story]
        assert scores == sorted(scores, reverse=True)
        assert not quiet or quiet[0]["score"] <= scores[0]
        for i in story + quiet:
            assert i["evidence"]["rows"] and i["evidence"]["method"]
            assert i["low_data"] == (i["n"] is not None and i["n"] < 10)
            assert "you must" not in i["headline"].lower()
    assert call(app, "POST", "/v1/insights", {**body, "scope": "nope"})[0] == 422


# -- Build Lab (champion_synergy, /v1/champions/{champion}/lab, /v1/champions/builds) -------


def _synergy_silver():
    """Five games. Team A: Rumble top with Vi (W, L, W) then Sejuani (L, W). Team B: Gnar top."""

    class S:
        games = pl.DataFrame(
            {
                "game_id": ["g1", "g2", "g3", "g4", "g5"],
                "patch": ["16.1"] * 5,
                "game_number": [1] * 5,
                "duration_s": [1800] * 5,
                "blue_team_id": ["A"] * 5,
            }
        )
        participants = pl.DataFrame(
            {
                "game_id": [g for g in ("g1", "g2", "g3", "g4", "g5") for _ in range(3)],
                "team_id": ["A", "A", "B"] * 5,
                "player_id": ["p1", "p2", "p9"] * 3 + ["p1", "p3", "p9"] * 2,
                "champion": ["Rumble", "Vi", "Gnar"] * 3 + ["Rumble", "Sejuani", "Gnar"] * 2,
                "role": ["top", "jungle", "top"] * 5,
                "won": [
                    w for a_won in (1, 0, 1, 0, 1) for w in (bool(a_won), bool(a_won), not a_won)
                ],
            }
        )

    return S()


def test_synergy_pairs_teammates_once_per_game_and_shrinks_toward_the_champions_own_rate():
    from stratejaiz.stats.core import patch_weights
    from stratejaiz.stats.synergy import champion_synergy_final, champion_synergy_suff

    suff = champion_synergy_suff(_synergy_silver())
    baseline = pl.DataFrame(
        {
            "champion": ["Rumble", "Vi", "Sejuani", "Gnar"],
            "role": ["top", "jungle", "jungle", "top"],
            "wins": [3, 2, 1, 2],
            "n": [5, 3, 2, 5],
        }
    )
    out = champion_synergy_final(suff, baseline, patch_weights(["16.1"], "16.1"))

    rumble = {r["partner"]: r for r in out.filter(pl.col("champion") == "Rumble").to_dicts()}
    assert set(rumble) == {"Vi", "Sejuani"}  # never itself, never the enemy Gnar
    vi, sej = rumble["Vi"], rumble["Sejuani"]
    assert (vi["n"], vi["wins"], sej["n"], sej["wins"]) == (3, 2, 2, 1)
    assert vi["prior"] == pytest.approx(0.6)  # Rumble top: 3 wins in 5 games
    assert vi["wr_shrunk"] == pytest.approx((2 + 10 * 0.6) / (3 + 10))  # 8/13 = 0.6154
    assert sej["wr_shrunk"] == pytest.approx((1 + 10 * 0.6) / (2 + 10))  # 7/12 = 0.5833
    assert vi["low_data"] and sej["low_data"]
    back = out.filter(pl.col("champion") == "Vi").row(0, named=True)
    assert (back["partner"], back["n"], back["wins"]) == ("Rumble", 3, 2)
    assert out.filter(pl.col("champion") == "Gnar").height == 0  # no teammates on team B


class LabContext(FakeContext):
    """Gold tables for the Build Lab routes, small enough to check by hand."""

    def __init__(self, k: float = 10.0) -> None:
        from types import SimpleNamespace

        from stratejaiz.settings import Settings, UsageSettings

        self.settings = Settings(usage=UsageSettings(prior_games=k))
        self.engine = SimpleNamespace(
            static_items=pl.DataFrame(
                {
                    "name": ["Boots", "Plated Steelcaps", "Mercury's Treads"],
                    "class": ["boots"] * 3,
                    "cost": [300, 1200, 1300],
                }
            )
        )
        self.gold = {
            "build_paths": pl.DataFrame(
                {
                    "champion": ["Rumble", "Rumble"],
                    "role": ["top", "top"],
                    "rank": [2, 1],
                    "path": ["X > Y > W", "X > Y > Z"],
                    "n": [5, 20],
                    "freq": [0.1, 0.4],
                    "wr": [0.4, 0.6],
                }
            ),
            "item_timing": pl.DataFrame(
                {
                    "champion": ["Rumble"] * 3,
                    "role": ["top"] * 3,
                    "item": ["X", "Y", "Z"],
                    "p50": [840.0, 1320.0, 1800.0],
                    "share": [0.9, 0.7, 0.5],
                    "n": [45, 35, 25],
                }
            ),
            "inventory_by_minute": pl.DataFrame(
                {
                    "champion": ["Rumble"] * 5,
                    "role": ["top"] * 5,
                    "t": [300, 360, 1200, 1200, 1200],
                    "item": [*["Plated Steelcaps"] * 3, "Mercury's Treads", "Boots"],
                    "share": [0.1, 0.3, 0.6, 0.3, 0.9],
                    "n": [5, 15, 30, 15, 45],
                    "games": [50] * 5,
                }
            ),
            "item_lift": pl.DataFrame(
                {
                    "champion": ["Gnar", "Jax", "Gnar", "Jax", "Gnar"],
                    "role": ["top"] * 5,
                    "enemy": ["Rumble"] * 5,
                    "item": ["A", "A", "B", "B", "C"],
                    "lift": [1.10, 1.00, 1.08, 1.04, None],
                    "n": [10, 30, 20, 20, 3],
                    "below_support": [False, False, False, False, True],
                }
            ),
            "champion_synergy": pl.DataFrame(
                {
                    "champion": ["Rumble"] * 4,
                    "role": ["top"] * 4,
                    "partner": ["Vi", "Sejuani", "Ahri", "Rell"],
                    "partner_role": ["jungle", "jungle", "mid", "support"],
                    "n": [3, 2, 40, 40],
                    "wins": [3, 0, 28, 12],
                    "prior": [0.5] * 4,
                    "win_rate": [1.0, 0.0, 0.7, 0.3],
                    "low_data": [True, True, False, False],
                }
            ),
        }

    def table(self, name: str) -> pl.DataFrame:
        return self.gold[name]


def test_lab_build_counter_pooling_and_synergy_follow_the_hand_checked_numbers():
    app = create_app(LabContext(), _config(False))

    status, _, raw = call(app, "GET", "/v1/champions/Rumble/lab?role=top")

    assert status == 200
    out = json.loads(raw)
    core = out["build"]["core"]
    assert core["items"] == ["X", "Y", "Z"]  # rank 1, not the first row
    assert (core["n"], core["wins"], core["win_rate"]) == (20, 12, 0.6)
    assert [t["p50_s"] for t in out["build"]["timings"]] == [840, 1320, 1800]
    boots = out["build"]["boots"]
    assert (boots["item"], boots["n"], boots["p50_s"]) == ("Plated Steelcaps", 30, 360)
    # A pools to (1.10*10 + 1.00*30) / 40 = 1.025 < 1.03: dropped. B: (1.08 + 1.04) / 2 = 1.06.
    assert [(c["item"], c["lift"], c["n"], c["builders"]) for c in out["counter"]] == [
        ("B", 1.06, 40, 2)
    ]
    best = out["synergy"]["best"]
    # K=10, prior 0.5: Ahri (28+5)/50 = .66, Vi (3+5)/13 = .6154, Sejuani (0+5)/12 = .4167.
    assert [p["partner"] for p in best] == ["Ahri", "Vi", "Sejuani"]
    assert best[0]["win_rate_shrunk"] == pytest.approx(0.66)
    assert best[1]["win_rate_shrunk"] == pytest.approx(round(8 / 13, 4))
    assert out["synergy"]["worst"][0]["partner"] == "Rell"  # (12+5)/50 = .34
    assert all(p["low_data"] == (p["n"] < 10) for p in best)


def test_lab_vs_one_builder_and_settings_k_change_the_answer():
    small_k = create_app(LabContext(k=0.0), _config(False))

    vs = json.loads(call(small_k, "GET", "/v1/champions/Rumble/lab?role=top&vs=Gnar")[2])

    assert [(c["item"], c["lift"], c["n"]) for c in vs["counter"]] == [
        ("A", 1.1, 10),
        ("B", 1.08, 20),
    ]
    assert vs["k"] == 0.0
    # K=0 is the raw rate: Vi's 3-0 now outranks Ahri's 28-12.
    assert [p["partner"] for p in vs["synergy"]["best"]][:2] == ["Vi", "Ahri"]
    assert call(small_k, "GET", "/v1/champions/Nope/lab?role=top")[0] == 422
    assert (
        json.loads(call(small_k, "GET", "/v1/champions/Rumble/lab?role=xx")[2])["error"]["code"]
        == "UNKNOWN_ROLE"
    )


def test_pick_builds_return_empty_entries_for_unknown_champions_and_roles():
    app = create_app(LabContext(), _config(False))
    picks = [
        {"champion": "Rumble", "role": "top"},
        {"champion": "Nobody", "role": "top"},
        {"champion": "Rumble", "role": "carry"},
        {"champion": "Vi", "role": "jungle"},
    ]

    status, _, raw = call(app, "POST", "/v1/champions/builds", {"picks": picks})

    assert status == 200
    b = json.loads(raw)["builds"]
    assert b[0] == {
        "champion": "Rumble",
        "role": "top",
        "items": ["X", "Y", "Z"],
        "boots": "Plated Steelcaps",
        "first_item_s": 840,
        "n": 20,
        "win_rate": 0.6,
        "low_data": False,
    }
    for entry in b[1:]:
        assert (entry["items"], entry["boots"], entry["n"], entry["win_rate"]) == (
            [],
            None,
            0,
            None,
        )
    too_many = {"picks": [picks[0]] * 11}
    assert call(app, "POST", "/v1/champions/builds", too_many)[0] == 422


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_real_lab_numbers_all_carry_n_and_builds_match_the_lab(real_app):
    app, ctx, _ = real_app
    top = ctx.table("champ_role_baseline").sort("n", descending=True).row(0, named=True)
    champion, role = top["champion"], top["role"]

    lab = json.loads(call(app, "GET", f"/v1/champions/{champion}/lab?role={role}")[2])
    builds = json.loads(
        call(
            app, "POST", "/v1/champions/builds", {"picks": [{"champion": champion, "role": role}]}
        )[2]
    )["builds"]

    core = lab["build"]["core"]
    assert core and 1 <= len(core["items"]) <= 3 and core["n"] > 0
    assert builds[0]["items"] == core["items"] and builds[0]["n"] == core["n"]
    assert all(c["lift"] >= 1.03 and c["n"] >= 8 for c in lab["counter"])
    partners = lab["synergy"]["best"] + lab["synergy"]["worst"]
    assert partners and all(p["low_data"] == (p["n"] < 10) for p in partners)
    shrunk = [p["win_rate_shrunk"] for p in lab["synergy"]["best"]]
    assert shrunk == sorted(shrunk, reverse=True)


# -- Draft story layer (D-124, /v1/draft/story) --------------------------------------------


def test_draft_phase_follows_picks_first_because_coaches_often_skip_bans():
    from stratejaiz.advise.draft_story import phase_of

    assert phase_of(0, 0) == "ban1"
    assert phase_of(0, 5) == "ban1"
    assert phase_of(0, 6) == "pick1"  # bans done, no picks yet
    assert phase_of(3, 0) == "pick1"  # picks without bans
    assert phase_of(6, 6) == "ban2"
    assert phase_of(6, 10) == "pick2"
    assert phase_of(8, 0) == "pick2"
    assert phase_of(10, 0) == "done"


@pytest.mark.skipif(not HAS_MODELS, reason="needs var/ gold tables")
def test_draft_story_ranks_phase_cards_and_never_suggests_used_champions(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    bans = [ctx.table("champ_role_baseline").sort("n", descending=True)["champion"][20]]
    cases = [
        ({"ours": [], "theirs": [], "bans": []}, "ban1"),
        ({"ours": ours[:2], "theirs": theirs[:1], "bans": bans}, "pick1"),
        ({"ours": ours, "theirs": theirs, "bans": bans}, "done"),
    ]
    for extra, phase in cases:
        body = {"our_team": a, "their_team": b, **extra}
        status, _, raw = call(app, "POST", "/v1/draft/story", body)
        assert status == 200, raw
        out = json.loads(raw)
        assert out["phase"] == phase
        assert out["headline"] and out["lead"]
        story = out["story"]
        assert len(story) <= 5
        scores = [i["score"] for i in story]
        assert scores == sorted(scores, reverse=True)
        used = {p["champion"] for p in extra["ours"] + extra["theirs"]} | set(extra["bans"])
        for i in story + out["quiet"]:
            assert i["evidence"]["rows"] and i["evidence"]["method"] and i["action"]
            assert i["low_data"] == (i["n"] is not None and i["n"] < 10)
            assert "you must" not in (i["headline"] + i["action"]).lower()
            if i["kind"] in ("ban", "their_ban", "answer", "protect"):
                assert i["champion"] not in used  # never ban or suggest a champion already taken
            if i["kind"] == "their_ban":
                assert 0 < i["baseline"] < i["value"]  # compared with the league ban rate, not 0
    bad = {"our_team": a, "their_team": b, "bans": ["NotAChampion"]}
    assert call(app, "POST", "/v1/draft/story", bad)[0] == 422


def test_draft_story_their_ban_card_compares_with_the_league_ban_rate():
    from stratejaiz.advise.insights import score_of

    # 18% of their games vs a 6% league rate on 142 games: a 12-point gap (effect 1.2).
    s = score_of(0.18, 0.06, 142, 10.0, 0.10)
    assert abs(s["effect"] - 1.2) < 1e-6
    # Against a 0% baseline the same habit would rank as effect 1.8: the league rate matters.
    assert score_of(0.18, 0.0, 142, 10.0, 0.10)["score"] > s["score"]


# -- Team scorecard (D-126, /v1/teams/{id}/scorecard) ---------------------------------------


def test_scorecard_percentile_counts_ties_half_and_sits_in_the_middle_when_alone():
    from stratejaiz.advise.scorecard import percentile

    assert percentile(5.0, [1.0, 2.0, 3.0, 9.0]) == 0.75  # 3 of 4 below
    assert percentile(3.0, [1.0, 3.0, 3.0, 9.0]) == 0.5  # 1 below + 2 ties x 0.5 = 2 of 4
    assert percentile(0.0, [1.0, 2.0]) == 0.0
    assert percentile(7.0, []) == 0.5  # nothing to compare: the middle, not the top


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_scorecard_has_five_areas_with_n_and_overall_is_their_mean(real_app):
    app, ctx, (a, _b) = real_app
    status, _, raw = call(app, "GET", f"/v1/teams/{a}/scorecard")
    assert status == 200, raw
    out = json.loads(raw)
    keys = [x["key"] for x in out["areas"]]
    assert keys == ["early", "objectives", "teamfights", "vision", "comfort"]
    scored = [x["percentile"] for x in out["areas"] if x["percentile"] is not None]
    assert scored and all(0 <= p <= 100 for p in scored)
    assert out["overall"] == round(sum(scored) / len(scored))
    for x in out["areas"]:
        assert x["n"] >= 0 and x["method"] and x["display"]
        assert x["low_data"] == (x["n"] < 10)
    # The team itself is never in its own comparison pool: the best early-game team scores 100.
    ident = ctx.table("team_identity").filter(ctx.table("team_identity")["n"] >= 10)
    best = ident.sort("gd15", descending=True)["team_id"][0]
    top = json.loads(call(app, "GET", f"/v1/teams/{best}/scorecard")[2])
    assert top["areas"][0]["percentile"] == 100
    assert call(app, "GET", "/v1/teams/nope/scorecard")[0] == 422


# -- Draft coach (D-127, draft_responses + /v1/draft/coach) ---------------------------------


def test_draft_responses_count_only_the_teams_next_pick_after_the_opponents_pick():
    from types import SimpleNamespace

    from stratejaiz.stats.draft import draft_responses_table

    rows = [  # game, seq, team, champion
        ("g1", 7, "A", "Taliyah"),
        ("g1", 8, "B", "Azir"),
        ("g1", 9, "B", "Vi"),
        ("g1", 10, "A", "Gnar"),
        ("g2", 7, "B", "Corki"),
        ("g2", 8, "A", "Taliyah"),
        ("g2", 9, "B", "Azir"),
        ("g3", 7, "B", "Azir"),
        ("g3", 8, "A", "Taliyah"),
        ("g3", 9, "B", "Sion"),
    ]
    draft = pl.DataFrame(
        {
            "game_id": [r[0] for r in rows],
            "seq": [r[1] for r in rows],
            "team_id": [r[2] for r in rows],
            "action": ["pick"] * len(rows),
            "champion": [r[3] for r in rows],
        }
    )
    out = draft_responses_table(SimpleNamespace(draft=draft))
    b = {
        r["champion"]: r
        for r in out.filter(
            pl.col("team_id") == "B", pl.col("opp_champion") == "Taliyah"
        ).to_dicts()
    }
    # g1 -> Azir, g2 -> Azir, g3 -> Sion; Azir picked BEFORE Taliyah in g3 never counts.
    assert {c: r["picks"] for c, r in b.items()} == {"Azir": 2, "Sion": 1}
    assert all(r["n"] == 3 for r in b.values())
    a = out.filter(pl.col("team_id") == "A", pl.col("opp_champion") == "Azir").to_dicts()
    # A faced Azir in g1 (next pick Gnar) and g3 (next pick Taliyah): two games, one each.
    assert sorted((r["champion"], r["picks"], r["n"]) for r in a) == [
        ("Gnar", 1, 2),
        ("Taliyah", 1, 2),
    ]


def test_coach_order_follows_the_pro_pick_order_for_each_side():
    from stratejaiz.advise.draft_coach import order_for

    assert order_for("blue") == [
        "ours",
        "theirs",
        "theirs",
        "ours",
        "ours",
        "theirs",
        "theirs",
        "ours",
        "ours",
        "theirs",
    ]
    assert order_for("red") == [
        "theirs",
        "ours",
        "ours",
        "theirs",
        "theirs",
        "ours",
        "ours",
        "theirs",
        "theirs",
        "ours",
    ]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_coach_steps_give_options_answers_and_never_suggest_a_taken_champion(real_app):
    app, ctx, (a, b) = real_app
    _ours, theirs = _real_comps(ctx)
    status, _, raw = call(app, "POST", "/v1/draft/coach", {"our_team": a, "their_team": b})
    assert status == 200, raw
    s0 = json.loads(raw)
    assert s0["step"] == 0 and s0["who"] == "ours" and 1 <= len(s0["options"]) <= 3
    deltas = [o["delta"] for o in s0["options"]]
    assert deltas == sorted(deltas, reverse=True)
    first = s0["options"][0]
    seq = [{"who": "ours", "champion": first["champion"], "role": first["role"]}]
    s1 = json.loads(
        call(app, "POST", "/v1/draft/coach", {"our_team": a, "their_team": b, "sequence": seq})[2]
    )
    assert s1["who"] == "theirs" and s1["usual"] and s1["answers"][0]["to"] == first["champion"]
    for u in s1["usual"]:
        assert u["champion"] != first["champion"] and 0 < u["share"] <= 1
    for r in s1["answers"][0]["pool"]:
        assert r["n"] >= 10 and r["p"] > 0.5  # lane rule: 10+ games, winning record
    for r in s1["answers"][0]["responses"] + s1["answers"][0]["pool"]:
        # every answer row says how much our chance moves if they pick it
        assert isinstance(r["delta"], float) and -1 < r["delta"] < 1
    bad = {
        "our_team": a,
        "their_team": b,
        "sequence": [{"who": "theirs", "champion": theirs[0]["champion"], "role": "top"}],
    }
    assert call(app, "POST", "/v1/draft/coach", bad)[0] == 422  # not their turn at B1 on blue


# -- Most played lineup (D-131) -------------------------------------------------------------


def test_most_played_lineup_ranks_by_games_then_wins_not_by_win_rate():
    from types import SimpleNamespace

    from stratejaiz.advise.usage import likely_lineup, most_played_lineup
    from stratejaiz.settings import UsageSettings

    trc = pl.DataFrame(
        {
            "team_id": ["F"] * 5,
            "patch": ["16.1"] * 5,
            "role": ["top", "top", "top", "mid", "mid"],
            "champion": ["Camille", "Aatrox", "Gwen", "Ahri", "Taliyah"],
            "picks": [3, 6, 6, 9, 8],
            "wins": [3, 4, 2, 6, 6],
        }
    )
    stats = pl.DataFrame(
        {
            "patch": ["16.1"] * 5,
            "champion": ["Camille", "Aatrox", "Gwen", "Ahri", "Taliyah"],
            "picks": [100] * 5,
            "wins": [70, 50, 50, 50, 50],
        }
    )
    tables = {"team_role_champions": trc, "champion_stats": stats}
    usage_settings = UsageSettings(weight_win_rate=0.6, prior_games=10, games_cap=20, min_games=3)
    ctx = SimpleNamespace(
        table=lambda name: tables[name], settings=SimpleNamespace(usage=usage_settings)
    )
    played = {r["role"]: r["champion"] for r in most_played_lineup(ctx, "F", None, set())}
    # Aatrox and Gwen tie on 6 games; Aatrox wins it on wins (4 vs 2). Camille 3/3 never leads.
    assert played["top"] == "Aatrox" and played["mid"] == "Ahri"
    best = {r["role"]: r["champion"] for r in likely_lineup(ctx, "F", None, set())}
    assert best["top"] == "Camille"  # the usage score still rewards the 3/3 record ("best record")


# -- Heroes insights (D-132) ----------------------------------------------------------------


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_heroes_insights_rank_champion_cards_and_comfort_leaves_gameplay(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    heroes = json.loads(call(app, "POST", "/v1/insights", {**body, "scope": "heroes"})[2])
    story = heroes["story"]
    assert 1 <= len(story) <= 5
    # Clear cards first, then cards without an interval ("most played" is descriptive since the
    # 2026-11-24 audit, I3), then "maybe"; scores fall within each tier.
    tier = {"clear": 0, None: 1, "maybe": 2}
    tiers = [tier[i.get("certainty")] for i in story]
    assert tiers == sorted(tiers)
    for t in set(tiers):
        scores = [i["score"] for i in story if tier[i.get("certainty")] == t]
        assert scores == sorted(scores, reverse=True)
    assert all(i.get("certainty") is None for i in story if i["kind"] == "most_played")
    kinds = {i["kind"] for i in story + heroes["quiet"]}
    assert kinds <= {
        "comfort",
        "most_played",
        "best_record",
        "one_trick",
        "pool_depth",
        "banned_vs",
    }
    for i in story + heroes["quiet"]:
        assert i["champion"] and i["evidence"]["rows"] and i["evidence"]["method"]
        assert i["low_data"] == (i["n"] is not None and i["n"] < 10)
    gameplay = json.loads(call(app, "POST", "/v1/insights", {**body, "scope": "opponent"})[2])
    assert all(i["kind"] != "comfort" for i in gameplay["story"] + gameplay["quiet"])


def test_most_played_card_compares_the_top_share_with_an_even_spread():
    from types import SimpleNamespace

    from stratejaiz.advise.hero_insights import _most_played

    pool = pl.DataFrame(
        {
            "team_id": ["F"] * 3,
            "role": ["mid"] * 3,
            "champion": ["Ahri", "Taliyah", "Sylas"],
            "games": [9, 8, 4],
            "wins": [6, 6, 3],
        }
    )
    ctx = SimpleNamespace(settings=SimpleNamespace(usage=SimpleNamespace(prior_games=10)))
    cards = _most_played(ctx, "F", "FURIA", 10.0, pool, 54)
    mid = cards[0]
    # Ahri 9 of 54 games (16.7%) vs an even spread of the 21 mid games over 3 champions (7/54 = 13%)
    assert mid["champion"] == "Ahri"
    assert mid["value"] == pytest.approx(9 / 54, abs=1e-4)
    assert mid["baseline"] == pytest.approx((21 / 3) / 54, abs=1e-4)


# -- Play the plan v2 story frames (D-133) --------------------------------------------------


def test_team_totals_count_gold_average_level_and_spikes_reached():
    from stratejaiz.advise.story_frames import team_totals

    frame = {"gold": 5000, "level": 10.0}
    players = [{"frames": [frame], "spikes": [{"t": 600}]}, {"frames": [frame], "spikes": []}]
    assert team_totals(players, 0, 599) == {"gold": 10000, "level": 10.0, "spikes": 0}
    assert team_totals(players, 0, 600)["spikes"] == 1


def test_power_curve_feeds_the_gold_gap_to_the_win_model():
    from types import SimpleNamespace

    import numpy as np

    from stratejaiz.advise.story_frames import TIMES, power_curve
    from stratejaiz.ml.features import FEATURE_NAMES

    gi = FEATURE_NAMES.index("gold_diff")
    seen = {}

    class M1:
        def predict(self, x):
            seen["rows"] = x.shape[0]
            return 0.5 + x[:, gi] / 10000

    ctx = SimpleNamespace(engine=SimpleNamespace(m1=M1()))
    diffs = [0.0] * len(TIMES)
    diffs[30] = 1500.0
    curve = power_curve(ctx, diffs, "blue")
    assert seen["rows"] == len(TIMES)  # one batched call
    assert curve[0] == 0.5 and curve[30] == 0.65 and np.isclose(curve[31], 0.5)


def test_inventory_keeps_one_pair_of_boots_and_one_dorans_starter():
    from stratejaiz.advise.story_frames import _one_per_slot

    items = [
        "Doran's Ring",
        "Ionian Boots of Lucidity",
        "Mercury's Treads",
        "Doran's Shield",
        "Malignance",
    ]
    assert _one_per_slot(items) == ["Doran's Ring", "Ionian Boots of Lucidity", "Malignance"]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_story_frames_route_returns_ten_players_with_71_frames_and_power(real_app):
    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    status, _, raw = call(app, "POST", "/v1/match/story-frames", body)
    assert status == 200
    d = json.loads(raw)
    assert len(d["players"]) == 10 and {p["team"] for p in d["players"]} == {"ours", "theirs"}
    for p in d["players"]:
        assert len(p["frames"]) == 71 and p["frames"][-1]["t"] == 2100
        assert p["low_data"] == (p["n"] < 10)
        assert (
            sum("Boots" in i or "Treads" in i or "Greaves" in i for i in p["frames"][-1]["items"])
            <= 1
        )
    assert len(d["power"]) == 71 and all(0 <= x["share"] <= 1 for x in d["power"])
    # A bigger expected gold lead never lowers our win chance at the same clock.
    gap = [x["ours"]["gold"] - x["theirs"]["gold"] for x in d["power"]]
    assert (d["power"][-1]["share"] > 0.5) == (gap[-1] > 0) or abs(gap[-1]) < 300


# -- Shared memo cache (v2.1 compute) -------------------------------------------------------


def test_memo_builds_once_returns_copies_and_keys_on_settings():
    from types import SimpleNamespace

    from stratejaiz.advise.context import memo
    from stratejaiz.settings import Settings, UsageSettings

    ctx = SimpleNamespace(cache={}, settings=Settings())
    calls = []

    def build():
        calls.append(1)
        return [{"x": 1}]

    first = memo(ctx, "k", build)
    first[0]["x"] = 99  # a caller changing its copy must not change the cache
    assert memo(ctx, "k", build) == [{"x": 1}] and len(calls) == 1
    ctx.settings = Settings(usage=UsageSettings(prior_games=40))
    memo(ctx, "k", build)
    assert len(calls) == 2  # new settings, new entry


def test_phase_label_matches_the_polars_phase_cut_points():
    from stratejaiz.stats.inputs import phase_label, phase_of

    clocks = [0, 359, 360, 839, 840, 1199, 1200, 2100]
    expected = pl.DataFrame({"t": clocks}).select(phase_of(pl.col("t")).alias("p"))["p"].to_list()
    assert (
        [phase_label(t) for t in clocks]
        == expected
        == ["0-6", "0-6", "6-14", "6-14", "14-20", "14-20", "20+", "20+"]
    )


# -- Story upgrades: thesis, shape, receipts (D-135) ----------------------------------------


def _card(kind, category, value, baseline, n, score, phase=None, element=None):
    c = {
        "id": f"{kind}:{category}",
        "kind": kind,
        "category": category,
        "value": value,
        "baseline": baseline,
        "n": n,
        "low_data": n < 10,
        "score": score,
        "headline": f"{category} card",
    }
    if phase:
        c["phase"] = phase
    if element:
        c["element"] = element
    return c


def test_thesis_picks_the_best_well_sampled_card_per_phase_and_writes_one_sentence():
    from stratejaiz.advise.thesis import thesis

    cards = [
        _card("dragon", "Dragons", 0.66, 0.5, 41, 1.2, element="Infernal"),
        _card("dragon", "Dragons", 0.8, 0.5, 6, 2.0, element="Ocean"),  # n < 10: never a chapter
        _card("fights", "Teamfights", 0.61, 0.5, 69, 0.9, phase="mid"),
        _card("snowball", "Comebacks", 0.04, 0.14, 54, 0.8),
        _card("baron", "Baron", 3.5, 3.0, 33, 0.1),  # below the score floor
    ]
    t = thesis("FURIA", cards)
    assert t["text"] == (
        "FURIA fight for Infernal drakes, win mid-game fights and rarely come back from behind."
    )
    assert [c["phase"] for c in t["chapters"]] == ["laning", "mid", "late"]
    assert [c["tone"] for c in t["chapters"]] == ["them", "them", "us"]


def test_thesis_is_none_without_a_clear_finding():
    from stratejaiz.advise.thesis import thesis

    assert thesis("X", [_card("fights", "Teamfights", 0.52, 0.5, 40, 0.1, phase="mid")]) is None


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_scorecard_shape_and_receipts_on_scouting_cards(real_app):
    app, ctx, (a, b) = real_app
    card = json.loads(call(app, "GET", f"/v1/teams/{b}/scorecard")[2])
    assert [p["minute"] for p in card["shape"]] == [10, 15, 20, 25] and card["shape_n"] > 0
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    for scope in ("opponent", "heroes"):
        d = json.loads(call(app, "POST", "/v1/insights", {**body, "scope": scope})[2])
        for i in d["story"]:
            r = i["evidence"]["receipt"]
            assert r["games"] >= 0 and r["patches"] and isinstance(r["fresh"], bool)
    opp = json.loads(call(app, "POST", "/v1/insights", {**body, "scope": "opponent"})[2])
    assert opp["thesis"] is None or opp["thesis"]["text"].startswith(ctx.team_names[b])


# -- Visible certainty (D-136) --------------------------------------------------------------


def test_wilson_interval_matches_the_textbook_values_and_widens_with_small_n():
    from stratejaiz.advise.certainty import wilson

    lo, hi = wilson(0.5, 100)
    assert lo == pytest.approx(0.4038, abs=1e-3) and hi == pytest.approx(0.5962, abs=1e-3)
    small = wilson(7 / 8, 8)
    assert small[1] - small[0] > hi - lo  # 7/8 is far less sure than 50/100


def test_certain_gap_is_zero_when_the_interval_covers_the_baseline():
    from stratejaiz.advise.certainty import certain_gap

    assert certain_gap(0.55, 0.7, 0.5) == pytest.approx(0.05)
    assert certain_gap(0.2, 0.35, 0.5) == pytest.approx(0.15)
    assert certain_gap(0.45, 0.6, 0.5) == 0.0


def test_benjamini_hochberg_rejects_only_what_survives_the_step_up_rule():
    from stratejaiz.advise.certainty import bh_reject

    # m = 4, q = 0.1: thresholds 0.025, 0.05, 0.075, 0.1 -> only the smallest passes,
    # though three are under 0.1 one by one
    assert bh_reject([0.01, 0.06, 0.08, 0.5]) == [True, False, False, False]
    assert bh_reject([0.01, 0.04, 0.2, 0.5]) == [True, True, False, False]
    assert bh_reject([0.3, 0.5]) == [False, False]


def test_certify_ranks_a_small_lucky_sample_below_a_large_clear_one():
    from stratejaiz.advise.certainty import certify
    from stratejaiz.advise.insights import rank

    def card(kind, value, base, n):
        return {
            "id": kind + str(n),
            "kind": kind,
            "value": value,
            "baseline": base,
            "n": n,
            "low_data": n < 10,
            "score": 9.0,
            "effect": 9.0,
            "confidence": 1.0,
        }

    lucky = card("comfort", 5 / 6, 0.5, 6)
    solid = card("fights", 0.66, 0.5, 200)
    other = {**card("baron", 3.5, 3.0, 30), "score": 0.4}  # not a rate: no interval
    story, _ = rank(certify([lucky, solid, other]))
    assert [c["id"] for c in story] == ["fights200", "baron30", "comfort6"]
    assert solid["certainty"] == "clear" and lucky["certainty"] == "maybe"
    assert lucky["score"] == 0.0 and solid["score"] > 0  # its interval covers the baseline
    assert other.get("certainty") is None and lucky["raw_score"] == 9.0


def test_eb_strength_is_large_when_the_spread_is_all_noise_and_small_when_teams_differ():
    from stratejaiz.advise.certainty import EB_MAX, eb_strength

    assert eb_strength([10, 10, 10, 10], [20, 20, 20, 20]) == EB_MAX
    k = eb_strength([2, 18, 4, 16, 10], [20, 20, 20, 20, 20])
    assert 2 <= k < 10


def test_heroes_cards_merge_per_champion_keeping_the_strongest():
    from stratejaiz.advise.certainty import merge_by_champion

    cards = [
        {"kind": "comfort", "champion": "Xin Zhao", "score": 0.2, "headline": "comfort"},
        {"kind": "most_played", "champion": "Xin Zhao", "score": 0.5, "headline": "most"},
        {"kind": "pool_depth", "champion": "Xin Zhao", "score": 0.3, "headline": "pool"},
    ]
    out = merge_by_champion(cards)
    merged = next(c for c in out if c["kind"] == "most_played")
    assert merged["facts"] == ["comfort"] and len(out) == 2


# -- What changed and win paths (D-137) -----------------------------------------------------


def test_difference_interval_is_clear_only_when_it_excludes_zero():
    from stratejaiz.advise.changes import diff_interval

    d, _lo, hi = diff_interval(3, 12, 27, 42)  # 25% recently vs 64% before
    assert d == pytest.approx(0.25 - 27 / 42) and hi < 0
    _d2, lo2, hi2 = diff_interval(5, 12, 20, 42)
    assert lo2 < 0 < hi2  # a small sample can't separate 42% from 48%


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_changes_and_win_paths_routes_return_labelled_data(real_app):
    app, ctx, (a, b) = real_app
    ch = json.loads(call(app, "GET", f"/v1/teams/{b}/changes")[2])
    for i in ch["items"]:
        assert (i["certainty"] == "clear") == (i["ci_low"] > 0 or i["ci_high"] < 0)
        assert i["series"] and i["low_data"] == (min(i["n_recent"], i["n_before"]) < 10)
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    wp = json.loads(call(app, "POST", "/v1/match/win-paths", body)[2])
    assert [r["key"] for r in wp["routes"]] == ["skirmish", "objectives", "scaling"]
    assert wp["best"] == max(wp["routes"], key=lambda r: (r["wp_start"], r["wp"]))["key"]
    assert all(0 <= r["wp"] <= 1 and r["n"] >= 0 for r in wp["routes"])


def test_mirror_to_blue_swaps_bases_and_keeps_top_lane_top():
    from stratejaiz.model.zones import MAP_MAX, zone_of
    from stratejaiz.stats.maps import mirror_to_blue

    def mirror(x, y):
        mx, my = mirror_to_blue(pl.lit(x), pl.lit(y))
        return pl.select(mx).item(), pl.select(my).item()

    assert mirror(MAP_MAX, MAP_MAX) == (0, 0)  # red base -> blue base
    top_red = (1200.0, 12500.0)  # top lane near the red side
    assert zone_of(*top_red) == "top_lane" and zone_of(*mirror(*top_red)) == "top_lane"
    assert mirror(*mirror(*top_red)) == top_red  # mirroring twice is the identity


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_story_spots_put_each_team_on_its_own_side(real_app):
    from stratejaiz.advise.story_frames import story_frames
    from stratejaiz.model.zones import MAP_MAX

    _, ctx, _ = real_app
    ours, theirs = _real_comps(ctx)
    blue = story_frames(ctx, ours, theirs, "blue")
    red = story_frames(ctx, ours, theirs, "red")
    b = next(p for p in blue["players"] if p["team"] == "ours" and p["spots"])
    r = next(p for p in red["players"] if p["team"] == "ours" and p["role"] == b["role"])
    sb, sr = b["spots"][0], r["spots"][0]
    assert (sr["x"], sr["y"]) == (round(MAP_MAX - sb["y"]), round(MAP_MAX - sb["x"])) or abs(
        sr["x"] - (MAP_MAX - sb["y"])
    ) <= 1


# -- Team styles: fast and slow starts (D-139) ----------------------------------------------


def test_classify_puts_kills_above_the_league_median_in_fast():
    from stratejaiz.stats.styles import classify

    got = pl.DataFrame({"k": [0, 1, 2, 5]}).select(classify(pl.col("k"), 1.0).alias("s"))["s"]
    assert got.to_list() == ["slow", "slow", "fast", "fast"]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_playbook_styles_split_all_the_teams_games(real_app):
    app, ctx, (_, b) = real_app
    book = json.loads(call(app, "GET", f"/v1/draft/playbook?team={b}")[2])
    styles = {s["style"]: s for s in book["styles"]}
    games = int(ctx.table("teams").filter(pl.col("team_id") == b)["games"][0])
    assert set(styles) <= {"fast", "slow"} and sum(s["games"] for s in styles.values()) == games
    assert book["kills10_cut"] is not None
    for s in styles.values():
        assert s["low_data"] == (s["n"] < 10) and 0 <= (s["first_dragon"] or 0) <= 1


# -- Decision moments (D-140) ---------------------------------------------------------------


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_plan_options_carry_reply_outcomes_and_failure_states(real_app):
    from stratejaiz.advise.planning import FAIL_STATES

    app, ctx, (a, b) = real_app
    ours, theirs = _real_comps(ctx)
    body = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs}
    gp = json.loads(call(app, "POST", "/v1/match/plan", body)[2])
    seen_reply = False
    for ph in gp["phases"]:
        for o in ph["options"]:
            if o["replies"]:
                seen_reply = True
                assert sum(r["p"] for r in o["replies"]) == pytest.approx(1.0, abs=0.01)
                assert all(0 <= r["wp"] <= 1 for r in o["replies"])
            # a failure value exists exactly for the moves with a defined failure state
            assert (o["fail"] is not None) == (o["action"] in FAIL_STATES)
            if o["fail"] and o["action"] == "dragon":
                assert o["fail"]["wp"] < o["wp_after"]  # losing the dragon is worse than taking it
    assert seen_reply


# -- Team-strength start (D-144) ------------------------------------------------------------


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_team_start_depends_on_the_teams_and_mirrors_between_them(real_app):
    from stratejaiz.advise.team_start import team_start

    _, ctx, (a, b) = real_app
    ab = team_start(ctx, a, b, "blue")
    ba = team_start(ctx, b, a, "red")
    # The same game seen from each side: our chance and theirs add to about 1.
    assert ab["start"] + ba["start"] == pytest.approx(1.0, abs=0.01)
    # Linked teams move the start away from the side-only value; unlinked ones keep it (D-147).
    assert (ab["start"] != ab["side_wp"]) == ab["coverage"]["comparable"]
    assert {ab["ours"]["side"], ab["theirs"]["side"]} == {"blue", "red"}
    assert ab["ours"]["games"] > 0 and 0 < ab["ours"]["rate"] < 1
    # The shown steps end at the start, and the opponent's view is its complement (D-145).
    assert ab["steps"][-1]["value"] == ab["start"] and ab["steps"][0]["value"] == ab["side_wp"]
    assert ab["their_view"] == pytest.approx(1 - ab["start"], abs=1e-4)
    assert ab["their_view"] == pytest.approx(ba["start"], abs=0.01)
    # The shown terms add up to the start (D-146), and the swapped-sides value is its own game.
    import math

    terms = ab["terms"]
    assert terms["side"] + terms["ours"] + terms["theirs"] == pytest.approx(
        terms["total"], abs=1e-3
    )
    assert 1 / (1 + math.exp(-terms["total"])) == pytest.approx(ab["start"], abs=1e-3)
    assert ab["swapped"] == pytest.approx(team_start(ctx, a, b, "red")["start"], abs=1e-4)


def test_team_start_pulls_small_records_toward_the_league():
    from stratejaiz.advise.certainty import shrink

    # 3 of 3 on blue with K = 10 and a 52.7% league rate is about 64%, not 100%.
    assert shrink(3, 3, 0.527, 10) == pytest.approx((3 + 5.27) / 13, abs=1e-4)


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_team_start_falls_back_to_the_side_when_the_teams_share_no_opponents(real_app):
    from stratejaiz.advise.team_start import team_start

    _, ctx, _ = real_app
    ids = {v: k for k, v in ctx.team_names.items()}
    if not {"Cloud9 Kia", "T1", "Gen.G Esports"} <= set(ids):
        pytest.skip("named teams not in this data")
    apart = team_start(ctx, ids["Cloud9 Kia"], ids["T1"], "blue")
    assert apart["coverage"] == {
        "shared_opponents": 0,
        "h2h_games": 0,
        "comparable": False,
        "team_records": True,
    }
    assert apart["start"] == apart["side_wp"] and apart["terms"]["ours"] == 0
    linked = team_start(ctx, ids["T1"], ids["Gen.G Esports"], "blue")
    assert linked["coverage"]["comparable"] and linked["coverage"]["h2h_games"] > 0
    assert linked["start"] != linked["side_wp"]


@pytest.mark.skipif(not HAS_MODELS, reason="var/ artefacts not built")
def test_settings_turn_team_records_off_and_move_the_dragon_and_lane_lines(real_app):
    from stratejaiz.advise.dragons import dragons_report
    from stratejaiz.advise.game_plan import lane_style
    from stratejaiz.advise.team_start import team_start
    from stratejaiz.settings import Settings

    _, ctx, _ = real_app
    ids = {v: k for k, v in ctx.team_names.items()}
    if not {"T1", "Gen.G Esports"} <= set(ids):
        pytest.skip("named teams not in this data")
    saved = ctx.settings
    try:
        ctx.settings = Settings.model_validate({"draft": {"use_team_records": False}})
        off = team_start(ctx, ids["T1"], ids["Gen.G Esports"], "blue")
        assert off["start"] == off["side_wp"] and not off["coverage"]["comparable"]
        ctx.settings = Settings.model_validate({"dragons": {"fight_for": 0.55, "give_up": 0.45}})
        loose = dragons_report(ctx, ids["T1"], "blue")
        ctx.settings = Settings()
        strict = dragons_report(ctx, ids["T1"], "blue")
        assert set(strict["fight_for"]) <= set(loose["fight_for"])
        assert set(strict["give_up"]) <= set(loose["give_up"])
    finally:
        ctx.settings = saved
    assert lane_style(0.52, True, push_at=0.51, survive_at=0.45) == "push"
    with pytest.raises(ValueError):
        Settings.model_validate({"dragons": {"fight_for": 0.56, "give_up": 0.45, "x": 1}})
    with pytest.raises(ValueError):
        Settings.model_validate({"lane": {"push_at": 0.5, "survive_at": 0.5}})
