"""Planner fixes from the 2026-11-24 analytics audit (docs/audit/2026-11-24-analytics-audit.md).

H8: option values and M6 next states are measured from the query state (DR on the change, M6 as
a delta), not from the similar states' own win chance. L10: the DR bootstrap refits the outcome
model per replicate. L7: low-data spikes weigh less and carry n. M12/L6: the Markdown export
prints changes and their interval in percentage points.
"""

import numpy as np
import polars as pl
import pytest

import stratejaiz.planner.evaluate as evaluate
from stratejaiz.api.exports import prep_markdown
from stratejaiz.ml.actions import ACTIONS
from stratejaiz.ml.features import FEATURE_NAMES
from stratejaiz.planner.options import root_options
from stratejaiz.planner.search import plan
from stratejaiz.planner.spikes import spike_windows
from stratejaiz.planner.transition import neighbour_view, sample_mean, within_bounds
from test_planner import synthetic_engine

G = FEATURE_NAMES.index("gold_diff")
T = FEATURE_NAMES.index("t")


def _sigmoid(x: float) -> float:
    return float(1 / (1 + np.exp(-x)))


# In the synthetic engine, team A at 10:00 (gold even) takes dragon in half the games and is
# +2,000 gold 3 minutes later; the stub M1 is sigmoid(gold_diff / 1000).
DRAGON_CHANGE = _sigmoid(2) - 0.5


def _at_gold(engine, gold: float) -> np.ndarray:
    state = engine.x[0].copy()  # team A at 10:00, even
    state[G] = gold
    return state


def _option(options, action: str):
    return next(o for o in options if o.action == action)


# -- H8: options (DR on the change) ---------------------------------------------------------


def test_option_change_is_the_same_from_an_even_and_a_behind_state():
    engine = synthetic_engine()
    behind = _at_gold(engine, -1500)

    even_dragon = _option(root_options(engine, engine.x[0], "A"), "dragon")
    behind_dragon = _option(root_options(engine, behind, "A"), "dragon")

    # Before the fix the behind state read +69.8 pts: the neighbours' 88% minus its own 18%.
    assert even_dragon.dwp == pytest.approx(DRAGON_CHANGE, abs=1e-6)
    assert behind_dragon.dwp == pytest.approx(DRAGON_CHANGE, abs=1e-6)


def test_option_value_is_the_query_win_chance_plus_the_change_and_its_interval_follows():
    engine = synthetic_engine()
    behind = _at_gold(engine, -1500)
    now = _sigmoid(-1.5)

    dragon = _option(root_options(engine, behind, "A"), "dragon")

    assert dragon.value == pytest.approx(now + DRAGON_CHANGE, abs=1e-6)
    assert dragon.ci90[0] <= dragon.value + 1e-9 <= dragon.ci90[1] + 2e-9
    assert dragon.ci90[0] == pytest.approx(now + DRAGON_CHANGE, abs=1e-6)  # every taker gained
    assert dragon.ci90[1] == pytest.approx(now + DRAGON_CHANGE, abs=1e-6)  # the same amount


def test_option_value_stays_a_probability_far_ahead():
    engine = synthetic_engine()
    ahead = _at_gold(engine, 6000)  # now = 99.8%; now + 38 pts would pass 100%

    dragon = _option(root_options(engine, ahead, "A"), "dragon")

    assert dragon.value == pytest.approx(1.0)
    assert dragon.dwp == pytest.approx(1.0 - _sigmoid(6), abs=1e-9)
    assert 0.0 <= dragon.ci90[0] <= dragon.ci90[1] <= 1.0


def test_options_report_how_far_the_similar_states_are():
    engine = synthetic_engine()

    near = root_options(engine, engine.x[0], "A")
    far = root_options(engine, _at_gold(engine, -1500), "A")

    assert all(o.neighbour_distance == pytest.approx(0.0, abs=1e-6) for o in near)
    assert all(o.neighbour_distance > 0.5 for o in far)


# -- H8: M6 transition as a delta -----------------------------------------------------------


def test_next_state_is_the_query_moved_by_the_neighbours_change():
    engine = synthetic_engine()
    behind = _at_gold(engine, -1500)
    rows, _ = engine.index.query(behind, 600, k=300)

    tr = sample_mean(
        engine,
        neighbour_view(engine, rows),
        ACTIONS.index("dragon"),
        ACTIONS.index("reset_farm"),
        behind,
    )

    # Before the fix: the neighbours' own next state, +2,000 gold, whatever the query held.
    assert tr.state[G] == pytest.approx(500.0)
    assert tr.state[T] == 780.0  # the clock still advances by 3 minutes


def test_planner_step_from_a_behind_state_keeps_the_deficit():
    engine = synthetic_engine()
    behind = _at_gold(engine, -1500)

    step = plan(engine, behind, "B", depth=1).principal.steps[0]

    assert step.action == "dragon"
    assert step.value == pytest.approx(_sigmoid(0.5), abs=1e-6)  # -1,500 + 2,000 gold
    assert step.dwp == pytest.approx(_sigmoid(0.5) - _sigmoid(-1.5), abs=1e-6)


def test_next_state_keeps_flags_in_range_when_the_change_would_push_them_out():
    engine = synthetic_engine()
    baron = FEATURE_NAMES.index("baron_own")
    engine.x[engine.next_row[engine.next_row >= 0], baron] = 1.0  # every neighbour gains Baron
    state = engine.x[0].copy()
    state[baron] = 1.0  # the query already has the buff
    rows, _ = engine.index.query(state, 600, k=300)

    tr = sample_mean(
        engine,
        neighbour_view(engine, rows),
        ACTIONS.index("dragon"),
        ACTIONS.index("reset_farm"),
        state,
    )

    assert tr.state[baron] == 1.0  # 1 + 1 would be "two Baron buffs"


def test_bounds_clip_flags_and_counts_and_leave_differences_free():
    x = np.zeros(len(FEATURE_NAMES))
    x[FEATURE_NAMES.index("baron_own")] = 1.4
    x[FEATURE_NAMES.index("elder_enemy")] = -0.2
    x[FEATURE_NAMES.index("dragons_own")] = -0.5
    x[G] = -3000.0

    out = within_bounds(x)

    assert out[FEATURE_NAMES.index("baron_own")] == 1.0
    assert out[FEATURE_NAMES.index("elder_enemy")] == 0.0
    assert out[FEATURE_NAMES.index("dragons_own")] == 0.0
    assert out[G] == -3000.0


# -- L10: outcome model refit inside the bootstrap ------------------------------------------


def _confounded(n: int = 400, seed: int = 3):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    p1 = 1 / (1 + np.exp(-0.7 * x))
    a = (rng.random(n) < p1).astype(int)
    y = 0.5 + 0.2 * x + 0.1 * a + rng.normal(0, 0.05, n)
    return x, a, y, np.column_stack([1 - p1, p1])


def test_bootstrap_refits_the_outcome_model_in_every_replicate(monkeypatch):
    x, a, y, prop = _confounded()
    q = evaluate.linear_outcome_model(x, y, a, 2)
    groups = np.arange(len(x)) // 4
    calls = []
    real = evaluate.linear_outcome_model
    monkeypatch.setattr(
        evaluate, "linear_outcome_model", lambda *args: calls.append(1) or real(*args)
    )

    fixed = evaluate.dr_values(y, a, prop, q, groups, np.array([0.5, 0.5]))
    fixed_calls = len(calls)
    refit = evaluate.dr_values(y, a, prop, q, groups, np.array([0.5, 0.5]), score=x)

    assert fixed_calls == 0
    assert len(calls) == evaluate.BOOTSTRAP
    assert [v.value for v in refit] == [v.value for v in fixed]  # the point estimate is unchanged
    assert [v.ci90 for v in refit] != [v.ci90 for v in fixed]


def test_root_options_ask_for_the_refit(monkeypatch):
    engine = synthetic_engine()
    calls = []
    real = evaluate.linear_outcome_model
    monkeypatch.setattr(
        evaluate, "linear_outcome_model", lambda *args: calls.append(1) or real(*args)
    )

    root_options(engine, engine.x[0], "A")

    assert len(calls) == evaluate.BOOTSTRAP


# -- L7: spike weights ----------------------------------------------------------------------


def _spikes(n_ours: int, n_theirs: int):
    spikes = pl.DataFrame(
        {
            "champion": ["Us", "Them"],
            "role": ["mid", "mid"],
            "spike": ["level_6", "level_6"],
            "p50": [300.0, 300.0],
            "n": [n_ours, n_theirs],
            "low_data": [n_ours < 10, n_theirs < 10],
        }
    )
    bumps = pl.DataFrame(
        schema={"champion": pl.String, "role": pl.String, "spike": pl.String, "wp_bump": pl.Float64}
    )
    return spikes, bumps


def test_a_spike_from_one_game_counts_a_tenth_of_a_well_seen_one():
    spikes, bumps = _spikes(n_ours=100, n_theirs=1)

    out = spike_windows([("Us", "mid")], [("Them", "mid")], spikes, bumps)

    assert out["curve"][5] == {"minute": 5, "ours": 1.0, "theirs": 0.1}
    assert out["windows"] == [{"kind": "fight", "from": 5, "to": 35}]


def test_spikes_carry_their_sample_size_and_low_data_flag():
    spikes, bumps = _spikes(n_ours=5, n_theirs=40)

    out = spike_windows([("Us", "mid")], [("Them", "mid")], spikes, bumps)

    by_team = {s["team"]: s for s in out["spikes"]}
    assert (by_team["ours"]["n"], by_team["ours"]["low_data"], by_team["ours"]["w"]) == (
        5,
        True,
        0.5,
    )
    assert (by_team["theirs"]["n"], by_team["theirs"]["low_data"], by_team["theirs"]["w"]) == (
        40,
        False,
        1.0,
    )


# -- M12 / L6: export units -----------------------------------------------------------------


def _prep(options: list[dict]) -> dict:
    return {
        "our_team": {"name": "Us"},
        "their_team": {"name": "Them"},
        "side": "blue",
        "game_number": 1,
        "verdict": {"start_wp": 0.52, "lane_edge": 0.0, "lanes_counted": 0},
        "lanes": [],
        "plan": {
            "start_wp": 0.525,
            "line": {
                "steps": [{"t": 360, "action": "dragon", "wp_after": 0.62, "dwp": 0.095, "n": 26}]
            },
            "options": options,
            "caveat": "Pros in similar states.",
        },
        "builds": [],
        "spikes": {"windows": []},
    }


def test_export_prints_the_option_interval_as_a_change_in_points():
    prep = _prep(
        [
            {"action": "dragon", "dwp": 0.095, "ci90": [0.596, 0.644], "n": 68},
            {"action": "reset_farm", "dwp": -0.105, "ci90": [0.397, 0.448], "n": 52},
        ]
    )

    md = prep_markdown(prep)

    assert "- dragon: +9.5 pts (90% +7.1 to +11.9 pts, n = 68)" in md
    m = chr(0x2212)  # the minus sign the drawers print
    assert f"- reset_farm: {m}10.5 pts (90% {m}12.8 to {m}7.7 pts, n = 52)" in md
    assert "- 6:00 dragon: WP after 62% (+9.5 pts, n = 26)" in md
