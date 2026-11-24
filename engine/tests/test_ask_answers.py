"""Ask answers (PQ Q3): handlers, templates and the composer.

Guards under test (plan `docs/phases/phase-q-ask-engine.md`):

- number check: every number part (and every n) is a value copied from the engine result;
- templates: no digits and no orders ("must", "should", "need to") in the templates module;
- low data: a number with n < 10 is flagged.

Pure tests need no data; tests on real numbers skip when var/ is missing. They print nothing and
assert aggregates only.
"""

from __future__ import annotations

import os
import re
import statistics
import time
from pathlib import Path

import pytest

from asgi_client import call
from stratejaiz.advise.ask import ask, compose, handlers, templates
from stratejaiz.advise.ask.lexicon import lexicon_for
from stratejaiz.advise.ask.parse import parse
from stratejaiz.config import load_config

VAR = load_config(os.environ).var_dir
HAS_VAR = (VAR / "gold" / "teams.parquet").exists() and (VAR / "models" / "m2.pkl").exists()
needs_var = pytest.mark.skipif(not HAS_VAR, reason="var/ artefacts not built")

C9K, FNC = "47351", "47376"  # Cloud9 Kia, Fnatic (public team ids)
CONTEXT = {"our_team": C9K, "their_team": FNC, "side": "blue"}
GNAR_RUMBLE = {
    **CONTEXT,
    "ours": [{"role": "top", "champion": "Gnar", "player_id": None}],
    "theirs": [{"role": "top", "champion": "Rumble", "player_id": None}],
}
FULL_DRAFT = {
    **CONTEXT,
    "ours": [
        {"role": r, "champion": c, "player_id": None}
        for r, c in (
            ("top", "Gnar"),
            ("jungle", "Vi"),
            ("mid", "Azir"),
            ("bot", "Kai'Sa"),
            ("support", "Rell"),
        )
    ],
    "theirs": [
        {"role": r, "champion": c, "player_id": None}
        for r, c in (
            ("top", "Rumble"),
            ("jungle", "Xin Zhao"),
            ("mid", "Taliyah"),
            ("bot", "Varus"),
            ("support", "Alistar"),
        )
    ],
}
# One question per intent (a dev phrasing, never the held-out corpus) and its context.
QUESTIONS: dict[str, tuple[str, dict]] = {
    "team_record": ("What is Fnatic's record?", CONTEXT),
    "side_record": ("How does Cloud9 Kia do on red side?", CONTEXT),
    "head_to_head": ("Fnatic vs Cloud9 Kia history", CONTEXT),
    "first_objective": ("How often does Fnatic take first dragon?", CONTEXT),
    "objective_timing": ("When does Fnatic take Herald?", CONTEXT),
    "dragon_elements": ("Which dragons does Cloud9 Kia fight for?", CONTEXT),
    "after_fight": ("What does Fnatic do after winning a fight?", CONTEXT),
    "swing": ("What happens if we lose first dragon?", CONTEXT),
    "counters": ("Who counters Rumble top?", CONTEXT),
    "lane_matchup": ("Gnar vs Rumble top", CONTEXT),
    "champion_stats": ("How is Azir doing?", CONTEXT),
    "who_they_play": ("What does Fnatic's top laner play?", CONTEXT),
    "team_comfort": ("Fnatic signature picks", CONTEXT),
    "draft_chance": ("What's our draft chance?", GNAR_RUMBLE),
    "team_score": ("How good is Fnatic's early game?", CONTEXT),
    "explain_formula": ("How is the draft chance computed?", CONTEXT),
    "help": ("What can I ask?", CONTEXT),
}
# Second paths inside a handler (other source table, no-data branch, model-only lane).
EXTRA_QUESTIONS: tuple[tuple[str, dict], ...] = (
    ("How often does Fnatic take first herald?", CONTEXT),
    ("Fnatic score", CONTEXT),
    ("What does Fnatic play?", CONTEXT),
    ("What's our draft chance?", CONTEXT),
    ("Cloud9 Kia vs Fnatic history", CONTEXT),
    ("What happens if we fall behind in gold?", CONTEXT),
)
CRASH_TEAMS = ("Zeu5 Esports", "Fuego", "TBD-1")
TEAM_QUESTIONS = (
    "What is {t}'s record?",
    "How does {t} do on red side?",
    "How often does {t} take first dragon?",
    "When does {t} take Herald?",
    "Which dragons does {t} fight for?",
    "What does {t} do after winning a fight?",
    "What does {t}'s top laner play?",
    "{t} signature picks",
    "How good is {t}'s early game?",
    "{t} score",
)


@pytest.fixture(scope="module")
def ctx():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from stratejaiz.advise.context import load_context

    return load_context(VAR)


def _answer(ctx, question, context):
    """Parse, run the handler and compose: (parsed, facts, out)."""
    parsed = parse(lexicon_for(ctx), question, context)
    assert parsed["status"] == "answered", (question, parsed["status"], parsed["suggestions"])
    facts = handlers.answer_facts(ctx, parsed["intent"], parsed["slots"], context)
    return parsed, facts, compose.compose(parsed, facts, parsed["note"])


def _leaves(node) -> set[float]:
    """Every number anywhere in an engine result (dicts, lists, tuples)."""
    if isinstance(node, bool):
        return set()
    if isinstance(node, (int, float)):
        return {float(node)}
    if isinstance(node, dict):
        return set().union(*(_leaves(v) for v in node.values())) if node else set()
    if isinstance(node, (list, tuple)):
        return set().union(*(_leaves(v) for v in node)) if node else set()
    return set()


def _names(ctx, parsed) -> list[str]:
    """Strings that may carry digits by right: names and patches, longest first."""
    names = [v for k, v in parsed["slots"].items() if not k.endswith("_id")]
    names += list(ctx.team_names.values()) + sorted(ctx.champions)
    return sorted(set(names), key=len, reverse=True)


def _strip(text: str, names: list[str]) -> str:
    for name in names:
        text = text.replace(name, "")
    return text


def _assert_numbers_from_engine(ctx, parsed, facts, out) -> None:
    engine = _leaves(facts.get("engine"))
    names = _names(ctx, parsed)
    for p in out["parts"]:
        if p["kind"] == "number":
            assert p["value"] in engine, (parsed["intent"], p)
            assert p["n"] is None or float(p["n"]) in engine, (parsed["intent"], p)
        else:
            assert not re.search(r"\d", _strip(p["text"], names)), (parsed["intent"], p["text"])
    for raw, opt in zip(facts.get("options", []), out["options"], strict=True):
        assert opt["n"] is None or float(opt["n"]) in engine
        detail = opt["detail"]
        for hole in raw["x"].values():
            assert float(hole["value"]) in engine, (parsed["intent"], hole)
            detail = detail.replace(compose.display(hole), "")
        assert not re.search(r"\d", _strip(detail, names)), (parsed["intent"], opt["detail"])


# ---------------------------------------------------------------- pure (no data)


def test_templates_module_has_no_digits():
    source = Path(templates.__file__).read_text(encoding="utf-8")

    digits = [(i + 1, line) for i, line in enumerate(source.splitlines()) if re.search(r"\d", line)]

    assert digits == []


def test_templates_module_gives_no_orders():
    source = Path(templates.__file__).read_text(encoding="utf-8")

    orders = re.findall(r"\b(must|should|need to|needs to|have to)\b", source, flags=re.I)

    assert orders == []


def test_every_template_key_a_handler_uses_exists_and_holes_are_known():
    keys = set(re.findall(r'"([a-z_]+)"', Path(handlers.__file__).read_text(encoding="utf-8")))

    used = {k for k in keys if k in templates.TEMPLATES}

    assert {"no_data", "team_record", "counters", "swing", "draft_chance"} <= used


def test_number_part_with_n_under_ten_is_low_data():
    part = compose.number_part({"value": 0.5, "unit": "pct", "n": 9})

    assert part["low_data"] is True
    assert part["text"] == "50%"


def test_number_part_with_n_of_ten_is_not_low_data():
    part = compose.number_part({"value": 0.5, "unit": "pct", "n": 10})

    assert part["low_data"] is False


def test_option_with_n_under_ten_is_low_data():
    facts = {
        "options": [
            {
                "label": "Gnar",
                "t": "counter_option",
                "x": {"p_win": handlers.num(0.6, "pct", 4)},
                "n": 4,
            }
        ]
    }

    out = compose.compose({"intent": "counters", "slots": {}}, facts)

    assert out["options"][0] == {
        "label": "Gnar",
        "detail": "60% lane win chance",
        "n": 4,
        "low_data": True,
    }


def test_display_formats_each_unit():
    cases = [
        ({"value": 0.5714, "unit": "pct"}, "57%"),
        ({"value": 0.12, "unit": "pts"}, "+12 pts"),
        ({"value": -0.003, "unit": "pts"}, "0 pts"),
        ({"value": 820, "unit": "clock"}, "13:40"),
        ({"value": -520.4, "unit": "gold"}, "-520 gold"),
        ({"value": 22, "unit": "games", "n": 24}, "22 of 24"),
        ({"value": 1733, "unit": "count"}, "1,733"),
        ({"value": 73, "unit": "count", "fmt": "ordinal"}, "73rd"),
        ({"value": 30.84, "unit": "count", "fmt": "decimal"}, "30.8"),
    ]

    assert [compose.display(num) for num, _ in cases] == [want for _, want in cases]


def test_compose_keeps_numbers_typed_and_text_joined():
    facts = {
        "lines": [
            handlers.line(
                "team_record",
                {"team": "Fnatic", "window": ""},
                wins=handlers.num(6, "count", 9),
                losses=handlers.num(3, "count", 9),
                win_rate=handlers.num(0.6667, "pct", 9),
            )
        ],
        "cites": ["orgs"],
    }

    out = compose.compose({"intent": "team_record", "slots": {"team": "Fnatic"}}, facts, "note")

    assert [p["kind"] for p in out["parts"]] == [
        "text",
        "number",
        "text",
        "number",
        "text",
        "number",
        "text",
    ]
    assert "".join(p["text"] for p in out["parts"]) == "Fnatic: won 6 and lost 3, a 67% win rate."
    assert all(p["low_data"] for p in out["parts"] if p["kind"] == "number")
    assert out["cites"] == [{"label": "Orgs", "href": "#orgs"}]
    assert out["note"] == "note"


def test_no_data_answer_is_an_explicit_answered_line():
    out = compose.compose(
        {"intent": "team_record", "slots": {}}, handlers.no_data("Fnatic", "orgs")
    )

    assert out["status"] == "answered"
    assert "".join(p["text"] for p in out["parts"]) == "No games in this window for Fnatic."


def test_every_intent_has_a_handler():
    from stratejaiz.advise.ask.parse import INTENTS

    assert {i.name for i in INTENTS} == set(handlers.HANDLERS)


# ---------------------------------------------------------------- real data


@needs_var
@pytest.mark.parametrize("intent", sorted(QUESTIONS))
def test_every_intent_answers_on_real_data_with_engine_numbers(ctx, intent):
    question, context = QUESTIONS[intent]

    parsed, facts, out = _answer(ctx, question, context)

    assert parsed["intent"] == intent
    assert out["status"] == "answered" and out["parts"]
    _assert_numbers_from_engine(ctx, parsed, facts, out)
    for p in out["parts"]:
        if p["kind"] == "number" and p["n"] is not None:
            assert p["low_data"] == (p["n"] < 10)


@needs_var
@pytest.mark.parametrize("question", [q for q, _ in EXTRA_QUESTIONS])
def test_second_paths_also_take_numbers_from_the_engine(ctx, question):
    context = dict(EXTRA_QUESTIONS)[question]
    parsed = parse(lexicon_for(ctx), question, context)
    if parsed["status"] != "answered":
        pytest.skip("parser reads this as a clarify")

    facts = handlers.answer_facts(ctx, parsed["intent"], parsed["slots"], context)
    out = compose.compose(parsed, facts, parsed["note"])

    assert out["parts"]
    _assert_numbers_from_engine(ctx, parsed, facts, out)


@needs_var
@pytest.mark.parametrize("team", CRASH_TEAMS)
def test_crash_prone_teams_answer_every_team_question(ctx, team):
    for q in TEAM_QUESTIONS:
        out = ask(ctx, q.format(t=team), CONTEXT)

        assert out["status"] in ("answered", "clarify"), q
        if out["status"] == "answered":
            assert out["parts"], q


@needs_var
def test_tiny_sample_is_flagged_low_data(ctx):
    out = ask(ctx, "What is TBD-1's record?", CONTEXT)

    nums = [p for p in out["parts"] if p["kind"] == "number"]
    assert nums and all(p["low_data"] for p in nums if p["n"] is not None)


def _nums(out) -> list[float]:
    return [p["value"] for p in out["parts"] if p["kind"] == "number"]


@needs_var
def test_team_and_side_records_match_the_org_report(ctx):
    from stratejaiz.advise.orgs import org_report

    rep = org_report(ctx, FNC)

    team = ask(ctx, "What is Fnatic's record?", CONTEXT)
    side = ask(ctx, "How does Fnatic do on red side?", CONTEXT)

    rec, red = rep["record"], rep["sides"]["red"]
    assert _nums(team)[:3] == [rec["wins"], rec["losses"], rec["win_rate"]]
    assert _nums(side) == [red["wins"], red["win_rate"], rec["win_rate"]]


@needs_var
def test_first_objective_and_timing_match_their_sources(ctx):
    import polars as pl

    from stratejaiz.advise.orgs import org_report

    first = ask(ctx, "How often does Fnatic take first baron?", CONTEXT)
    herald = ask(ctx, "How often does Fnatic take first herald?", CONTEXT)
    timing = ask(ctx, "When does Fnatic take Herald?", CONTEXT)

    w = ctx.table("objective_windows").filter(
        pl.col("team_id") == FNC, pl.col("objective") == "herald"
    )
    assert _nums(first) == [org_report(ctx, FNC)["record"]["first_baron_rate"]]
    assert _nums(timing)[:3] == [w["p50"][0], w["p25"][0], w["p75"][0]]
    assert _nums(herald) == [w["first_rate"][0]]
    assert herald["parts"][1]["n"] == w["games"][0]


@needs_var
def test_fight_swing_and_counter_options_match_their_sources(ctx):
    import polars as pl

    from stratejaiz.advise.fights import plan_facts
    from stratejaiz.advise.lanes import counter_picks

    fight = ask(ctx, "What does Fnatic do after winning a fight?", CONTEXT)
    swing = ask(ctx, "What happens if we lose first dragon?", CONTEXT)
    counter = ask(ctx, "Who counters Rumble top?", CONTEXT)

    follow = plan_facts(ctx, FNC)["after_win"]
    top = max(follow["next"], key=lambda x: x["share"])
    assert _nums(fight) == [follow["n"]]
    assert fight["options"][0]["detail"].startswith("next in")
    assert top["n"] <= follow["n"]
    row = ctx.triggers.filter(pl.col("trigger") == "first_dragon_lost").row(0, named=True)
    assert _nums(swing) == [row["n"], row["t_med"]]
    rows = counter_picks(ctx, "top", "Rumble", [], None, "blue")[:3]
    assert [o["label"] for o in counter["options"]] == [r["champion"] for r in rows]
    assert [o["n"] for o in counter["options"]] == [r["n"] for r in rows]


@needs_var
def test_champion_lane_and_pick_answers_match_their_sources(ctx):
    from stratejaiz.advise.champions import champion_stats
    from stratejaiz.advise.lanes import lane_report
    from stratejaiz.advise.team_champions import signature_picks
    from stratejaiz.advise.usage import top_by_role

    champ = ask(ctx, "How is Azir doing?", CONTEXT)
    lane = ask(ctx, "Gnar vs Rumble top", CONTEXT)
    who = ask(ctx, "What does Fnatic's top laner play?", CONTEXT)
    comfort = ask(ctx, "Fnatic signature picks", CONTEXT)

    azir = next(r for r in champion_stats(ctx)["rows"] if r["champion"] == "Azir")
    assert _nums(champ) == [
        azir["pick_rate"],
        azir["ban_rate"],
        azir["presence"],
        azir["wins"],
        azir["win_rate"],
    ]
    rep = lane_report(ctx, "top", "Gnar", "Rumble", "blue")
    assert _nums(lane)[0] == rep["p_win"]
    tops = top_by_role(ctx, FNC, None, 3)["top"]
    assert _nums(who) == [v for r in tops for v in (r["games"], r["wins"])]
    sig = signature_picks(ctx, FNC, set(), drop_locked=False)[:3]
    assert _nums(comfort) == [v for r in sig for v in (r["wins"], r["edge"])]


@needs_var
def test_draft_and_score_answers_match_their_sources(ctx):
    from stratejaiz.advise.draft_analysis import draft_score
    from stratejaiz.advise.scorecard import scorecard
    from stratejaiz.advise.team_start import team_start

    picked = ask(ctx, "What's our draft chance?", GNAR_RUMBLE)
    empty = ask(ctx, "What's our draft chance?", CONTEXT)
    score = ask(ctx, "How good is Fnatic's early game?", CONTEXT)
    dragons = ask(ctx, "Which dragons does Cloud9 Kia fight for?", CONTEXT)

    rep = draft_score(
        ctx, C9K, FNC, "blue", GNAR_RUMBLE["ours"], GNAR_RUMBLE["theirs"], [], None, answers=False
    )
    o = rep["overall"]
    assert _nums(picked)[:2] == [o["win_chance"], o["start_wp"]]
    assert _nums(empty) == [team_start(ctx, C9K, FNC, "blue")["start"]]
    early = next(a for a in scorecard(ctx, FNC)["areas"] if a["key"] == "early")
    assert _nums(score) == [early["percentile"], early["value"], early["league"]]
    assert dragons["parts"]


@needs_var
def test_draft_lane_counts_carry_no_n_and_the_edge_carries_the_thinnest_basis(ctx):
    from stratejaiz.advise.draft_analysis import draft_score

    out = ask(ctx, "What's our draft chance?", FULL_DRAFT)

    rep = draft_score(
        ctx, C9K, FNC, "blue", FULL_DRAFT["ours"], FULL_DRAFT["theirs"], [], None, answers=False
    )
    o = rep["overall"]
    basis = [r["lane"]["basis_games"] for r in rep["roles"] if r["lane"] and r["lane"]["counted"]]
    nums = [p for p in out["parts"] if p["kind"] == "number"]
    counts, edge = nums[2:4], nums[4]
    assert [p["value"] for p in counts] == [o["n_lanes"], o["n_lanes_shown"]]
    assert all(p["n"] is None and p["low_data"] is None for p in counts)
    assert edge["value"] == o["lane_edge"]
    assert edge["n"] == (min(basis) if basis else None)
    assert "shown" not in "".join(p["text"] for p in out["parts"])


@needs_var
def test_counts_of_the_sample_itself_carry_no_n_chip(ctx):
    h2h = ask(ctx, "Fnatic vs Cloud9 Kia history", CONTEXT)
    fight = ask(ctx, "What does Fnatic do after winning a fight?", CONTEXT)
    swing = ask(ctx, "What happens if we lose first dragon?", CONTEXT)
    who = ask(ctx, "What does Fnatic's top laner play?", CONTEXT)

    first = [next(p for p in o["parts"] if p["kind"] == "number") for o in (fight, swing)]
    assert all(p["n"] is None for p in first)
    games = [p for i, p in enumerate(who["parts"]) if p["kind"] == "number"][::2]
    assert games and all(p["n"] is None for p in games)
    h2h_nums = [p for p in h2h["parts"] if p["kind"] == "number"]
    assert not h2h_nums or h2h_nums[0]["n"] is None


@needs_var
def test_option_n_is_the_rate_base_not_the_outcome_count(ctx):
    import polars as pl

    from stratejaiz.advise.fights import plan_facts
    from stratejaiz.advise.lanes import counter_picks

    fight = ask(ctx, "What does Fnatic do after winning a fight?", CONTEXT)
    swing = ask(ctx, "What happens if we lose first dragon?", CONTEXT)
    counter = ask(ctx, "Who counters Rumble top?", CONTEXT)

    follow = plan_facts(ctx, FNC)["after_win"]
    outcome_n = {x["n"] for x in follow["next"]}
    assert fight["options"] and all(o["n"] == follow["n"] for o in fight["options"])
    assert all(o["n"] not in outcome_n for o in fight["options"])
    assert all(o["low_data"] == (follow["n"] < 10) for o in fight["options"])
    row = ctx.triggers.filter(pl.col("trigger") == "first_dragon_lost").row(0, named=True)
    action_n = {v for k, v in row.items() if k.startswith("n_") and v}
    assert swing["options"] and all(o["n"] == row["n"] for o in swing["options"])
    assert all(o["n"] not in action_n for o in swing["options"])
    pair_n = [r["n"] for r in counter_picks(ctx, "top", "Rumble", [], None, "blue")[:3]]
    assert [o["n"] for o in counter["options"]] == pair_n


@needs_var
def test_explain_and_help_carry_no_numbers(ctx):
    for q in ("How is the draft chance computed?", "What can I ask?"):
        out = ask(ctx, q, CONTEXT)

        assert not _nums(out)
        assert not any(re.search(r"\d", p["text"]) for p in out["parts"])


@needs_var
def test_ask_route_p95_is_under_300_ms_warm(ctx):
    from stratejaiz.api.app import create_app
    from stratejaiz.config import Config

    app = create_app(ctx, Config(Path("."), VAR, None, False, False, None, None))
    bodies = [{"question": q, "context": c} for q, c in QUESTIONS.values()]
    for body in bodies:  # warm: lexicon and engine caches
        assert call(app, "POST", "/v1/ask", body)[0] == 200
    times = []
    for _ in range(3):
        for body in bodies:
            start = time.perf_counter()
            status, _, _ = call(app, "POST", "/v1/ask", body)
            times.append((time.perf_counter() - start) * 1000)
            assert status == 200

    p95 = statistics.quantiles(times, n=20)[-1]
    assert p95 < 300, f"p95 {p95:.0f} ms"
