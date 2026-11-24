"""Planner on a synthetic state space with stub models (P6 exit tests).

The search must pick the known best line, prune low-n moves and flag fallbacks; DR must recover
the true value where the naive mean is biased; the overlap guard must hold; Baron never appears
before its window; spike windows follow the spike clocks.
"""

import numpy as np
import polars as pl
import pytest

from stratejaiz.ml.actions import ACTIONS
from stratejaiz.ml.features import FEATURE_NAMES, mirror
from stratejaiz.ml.state_index import build_index
from stratejaiz.planner import evaluate
from stratejaiz.planner.engine import Engine
from stratejaiz.planner.legal import legal_actions
from stratejaiz.planner.search import plan
from stratejaiz.planner.spikes import spike_windows

G = FEATURE_NAMES.index("gold_diff")
WINDOWS = {"dragon": (300, None), "baron": (1200, None), "grubs": (360, 900), "herald": (900, 1440)}


class StubWinProb:
    """P(win) = sigmoid(gold_diff / 1000)."""

    def predict(self, x: np.ndarray) -> np.ndarray:
        return 1 / (1 + np.exp(-np.atleast_2d(x)[:, G] / 1000))


class StubPolicy:
    """Uniform over every action, for every team."""

    def predict(self, x: np.ndarray, teams: list[str]) -> np.ndarray:
        return np.full((len(np.atleast_2d(x)), len(ACTIONS)), 1 / len(ACTIONS))


def _state(t: int, gold: float) -> dict:
    return {**dict.fromkeys(FEATURE_NAMES, 0.0), "t": float(t), "gold_diff": gold}


def synthetic_engine(n_games: int = 60, grubs_games: int = 0) -> Engine:
    """Team A at 10:00 takes dragon (half the games, +2,000 gold by 13:00) or resets (+0);
    team B always resets. `grubs_games` relabels a few A rows as grubs (low support)."""
    states, own, team, enemy_row, next_row, series = [], [], [], [], [], []
    for g in range(n_games):
        took_dragon = g % 2 == 0
        base = len(states)
        rows = [
            ("A", 600, 0.0),
            ("B", 600, 0.0),
            ("A", 780, 2000.0 if took_dragon else 0.0),
            ("B", 780, -2000.0 if took_dragon else 0.0),
        ]
        for i, (tm, t, gold) in enumerate(rows):
            states.append(_state(t, gold))
            label = np.zeros(len(ACTIONS), dtype=bool)
            action = "dragon" if (tm == "A" and t == 600 and took_dragon) else "reset_farm"
            if tm == "A" and t == 600 and not took_dragon and g < 2 * grubs_games:
                action = "grubs"
            label[ACTIONS.index(action)] = True
            own.append(label)
            team.append(tm)
            series.append(f"S{g}")
            enemy_row.append(base + (i ^ 1))
            next_row.append(base + i + 2 if t == 600 else -1)
    frame = pl.DataFrame(states)
    x = frame.select(FEATURE_NAMES).to_numpy().astype(float)
    own_arr = np.array(own)
    wp = StubWinProb().predict(x)
    nxt = np.array(next_row)
    wp_next = np.where(nxt >= 0, wp[np.maximum(nxt, 0)], wp)
    return Engine(
        m1=StubWinProb(),
        m7=StubPolicy(),
        index=build_index(frame),
        x=x,
        own=own_arr,
        primary=own_arr.argmax(axis=1),
        wp=wp,
        wp_next=wp_next,
        enemy_row=np.array(enemy_row),
        next_row=nxt,
        team=np.array(team),
        series=np.array(series),
        game=np.array(series),
        label=np.zeros(len(x)),
        t=x[:, FEATURE_NAMES.index("t")],
        windows=WINDOWS,
        gold={},
        static_items=pl.DataFrame(),
        static_champions=pl.DataFrame(),
    )


def test_search_picks_the_known_best_line():
    engine = synthetic_engine()

    p = plan(engine, engine.x[0], "B", depth=1)

    assert p.principal.steps[0].action == "dragon"
    assert p.principal.steps[0].value == pytest.approx(1 / (1 + np.exp(-2)), abs=1e-6)
    assert [a.steps[0].action for a in p.alternatives] == ["reset_farm"]


def test_low_support_moves_are_pruned_and_listed():
    engine = synthetic_engine(grubs_games=5)  # grubs taken in 5 games: 0 < n < 15

    p = plan(engine, engine.x[0], "B", depth=1)

    pruned = {d["action"]: d for d in p.pruned}
    assert {"grubs", "tower_top", "tower_mid", "tower_bot"} <= set(pruned)
    assert max(r["n"] for r in pruned["grubs"]["detail"]) == 5
    assert all(s.action not in pruned for s in p.principal.steps)


def test_fallback_to_action_only_is_flagged():
    engine = synthetic_engine()

    p = plan(engine, engine.x[0], "B", depth=1)

    replies = {r["reply"]: r for r in p.principal.steps[0].replies}
    others = [r for name, r in replies.items() if name != "reset_farm"]
    assert replies["reset_farm"]["fallback"] is False  # B always resets: the pair has support
    assert others and all(r["fallback"] for r in others)  # B never did these: action-only mean


def test_baron_is_never_legal_before_its_window():
    early = np.array([_state(900, 5000)[n] for n in FEATURE_NAMES])
    late = np.array([_state(1080, 5000)[n] for n in FEATURE_NAMES])

    assert ACTIONS.index("baron") not in legal_actions(early, WINDOWS)
    assert ACTIONS.index("baron") in legal_actions(late, WINDOWS)  # window opens by 21:00
    assert ACTIONS.index("skirmish") not in legal_actions(late, WINDOWS)  # outcome, not a move


def test_mirror_is_an_involution_and_flips_the_view():
    x = np.array([_state(600, 1500)[n] for n in FEATURE_NAMES])
    x[FEATURE_NAMES.index("dragons_own")] = 2
    x[FEATURE_NAMES.index("side_blue")] = 1

    m = mirror(x)

    assert m[G] == -1500 and m[FEATURE_NAMES.index("dragons_enemy")] == 2
    assert m[FEATURE_NAMES.index("side_blue")] == 0
    assert np.array_equal(mirror(m), x)


def _confounded(n: int = 6000, seed: int = 7, strength: float = 2.0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    p1 = 1 / (1 + np.exp(-strength * x))  # better states take the action more often
    a = (rng.random(n) < p1).astype(int)
    y = 0.5 + 0.2 * x + 0.1 * a + rng.normal(0, 0.05, n)
    prop = np.column_stack([1 - p1, p1])
    return x, a, y, prop


def test_dr_recovers_the_true_value_where_the_naive_mean_is_biased():
    x, a, y, prop = _confounded()
    q = evaluate.linear_outcome_model(x, y, a, 2)
    groups = np.arange(len(x)) // 10

    values = {
        v.action: v.value for v in evaluate.dr_values(y, a, prop, q, groups, np.array([0.5, 0.5]))
    }
    naive = y[a == 1].mean()

    assert values[1] == pytest.approx(0.6, abs=0.01)
    assert values[0] == pytest.approx(0.5, abs=0.01)
    assert abs(naive - 0.6) > 0.05  # the naive neighbour mean is biased upward


def test_dr_recovers_the_truth_with_a_wrong_outcome_model_and_right_propensities():
    # Milder confounding keeps every propensity >= 0.05, inside the weight clip of 20; with a
    # wrong outcome model, only the propensity correction can remove the bias.
    x, a, y, prop = _confounded(strength=0.7)
    q_wrong = evaluate.linear_outcome_model(np.zeros_like(x), y, a, 2)  # ignores the state

    values = {
        v.action: v.value
        for v in evaluate.dr_values(y, a, prop, q_wrong, np.arange(len(x)), np.array([0.5, 0.5]))
    }

    assert values[1] == pytest.approx(0.6, abs=0.01)
    assert values[0] == pytest.approx(0.5, abs=0.01)
    assert y[a == 1].mean() > 0.65  # the naive mean is far off


def test_options_below_the_overlap_guard_are_never_returned():
    x, a, y, prop = _confounded()
    q = evaluate.linear_outcome_model(x, y, a, 2)

    values = evaluate.dr_values(y, a, prop, q, np.arange(len(x)), np.array([0.97, 0.03]))

    assert [v.action for v in values] == [0]


def test_regret_is_best_supported_value_minus_taken():
    vals = [
        evaluate.OptionValue(0, 0.5, (0.4, 0.6), 20, 0.5),
        evaluate.OptionValue(1, 0.62, (0.5, 0.7), 20, 0.5),
    ]

    assert evaluate.regret(vals, 0) == pytest.approx(0.12)
    assert evaluate.regret(vals, 5) is None


def test_spike_windows_follow_who_spikes_first():
    spikes = pl.DataFrame(
        {
            "champion": ["Us", "Us", "Them"],
            "role": ["mid", "mid", "mid"],
            "spike": ["level_6", "item_1", "level_6"],
            "p50": [300.0, 600.0, 480.0],
            "n": [20, 20, 20],  # 10+ games: every spike counts fully (weights: L7)
            "low_data": [False, False, False],
        }
    )
    bumps = pl.DataFrame(
        schema={"champion": pl.String, "role": pl.String, "spike": pl.String, "wp_bump": pl.Float64}
    )

    w = spike_windows([("Us", "mid")], [("Them", "mid")], spikes, bumps)["windows"]

    assert w[0] == {"kind": "fight", "from": 5, "to": 7}  # 1-0 from 5:00, 1-1 at 8:00
    assert w[1]["kind"] == "fight" and w[1]["from"] == 10  # 2-1 from 10:00


def test_objectives_respect_respawn_and_single_spawns_within_a_line():
    late = np.array([_state(1500, 0)[n] for n in FEATURE_NAMES])
    grubs_time = np.array([_state(600, 0)[n] for n in FEATURE_NAMES])

    after_dragon = legal_actions(late, WINDOWS, history=["dragon"])
    after_grubs = legal_actions(grubs_time, WINDOWS, history=["grubs", "tower_top"])

    assert ACTIONS.index("dragon") not in after_dragon
    assert ACTIONS.index("baron") in after_dragon
    assert ACTIONS.index("grubs") not in after_grubs
    assert ACTIONS.index("dragon") in legal_actions(late, WINDOWS, history=["dragon", "baron"])
