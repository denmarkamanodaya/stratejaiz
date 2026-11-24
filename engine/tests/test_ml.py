"""Model code on synthetic data (P5 exit: feature build, no series in both train and test),
plus checks of the FM gradients, state index, action labels, policy and spike bumps."""

import numpy as np
import polars as pl
import pytest

from stratejaiz.ml import actions, features, fm, policy, spikes, state_index


def _team_frames():
    rows = []
    for g, (blue, red, winner) in {"G1": ("A", "B", "A"), "G2": ("C", "D", "D")}.items():
        for t in (0, 30, 60):
            for team, gold in ((blue, 1000 + t * 10), (red, 1000)):
                rows.append(
                    {
                        "game_id": g,
                        "team_id": team,
                        "t": t,
                        "gold": gold,
                        "xp": 500,
                        "kills": 1 if team == blue and t == 60 else 0,
                        "towers": 0,
                        "plates": 0,
                        "inhibs": 0,
                        "dragons": 3 if team == blue else 0,
                        "grubs": 0,
                        "herald": 0,
                        "baron_on": False,
                        "elder_on": False,
                        "won": team == winner,
                    }
                )
    games = pl.DataFrame(
        {
            "game_id": ["G1", "G2"],
            "series_id": ["S1", "S2"],
            "patch": ["16.6", "16.8"],
            "blue_team_id": ["A", "C"],
            "winner_team_id": ["A", "D"],
        }
    )
    return pl.DataFrame(rows), games


def test_state_frame_builds_mirrored_diffs_labels_and_soul_point():
    frames, games = _team_frames()

    sf = features.state_frame(frames, games)

    row = sf.filter(pl.col("game_id") == "G1", pl.col("team_id") == "A", pl.col("t") == 60).row(
        0, named=True
    )
    mirror = sf.filter(pl.col("game_id") == "G1", pl.col("team_id") == "B", pl.col("t") == 60).row(
        0, named=True
    )
    assert (row["gold_diff"], mirror["gold_diff"]) == (600, -600)
    assert (row["kills_diff"], row["soul_point_own"], mirror["soul_point_enemy"]) == (1, 1, 1)
    assert (row["label"], mirror["label"], row["side_blue"], mirror["side_blue"]) == (1, 0, 1, 0)
    assert sf.height == 12


def test_no_series_is_in_both_train_and_test():
    frame = pl.DataFrame(
        {
            "series_id": ["S1", "S1", "S2", "S3"],
            "patch_o": [
                16 * 24 + 6,
                16 * 24 + 7,
                16 * 24 + 5,
                16 * 24 + 9,
            ],  # S1 spans 16.6 -> 16.7
        }
    )

    mask = features.is_holdout(frame)

    assert mask.tolist() == [True, True, False, True]
    test_series = set(frame.filter(pl.Series(mask))["series_id"])
    train_series = set(frame.filter(pl.Series(~mask))["series_id"])
    assert not test_series & train_series


def test_fm_gradients_match_finite_differences():
    rng = np.random.default_rng(0)
    model = fm.FM(0.1, rng.normal(0, 0.1, 6), rng.normal(0, 0.1, (6, 3)))
    idx = np.array([[0, 2, 4], [1, 3, 5]])
    val = np.array([[1.0, 0.5, 1.0], [1.0, 1.0, -0.5]])
    y, off, w = np.array([1.0, 0.0]), np.array([0.2, -0.1]), np.array([1.0, 2.0])

    def loss(m: fm.FM) -> float:
        p = m.predict(idx, val, off)
        return float(-(w * (y * np.log(p) + (1 - y) * np.log(1 - p))).sum() / w.sum())

    _, gw, gv = fm._gradients(model, idx, val, y, off, w, l2=0.0)
    h = 1e-6
    for i, f in ((2, 1), (5, 0)):
        model.v[i, f] += h
        up = loss(model)
        model.v[i, f] -= 2 * h
        down = loss(model)
        model.v[i, f] += h
        assert gv[i, f] == pytest.approx((up - down) / (2 * h), rel=1e-4, abs=1e-8)
    model.w[3] += h
    up = loss(model)
    model.w[3] -= 2 * h
    down = loss(model)
    model.w[3] += h
    assert gw[3] == pytest.approx((up - down) / (2 * h), rel=1e-4, abs=1e-8)


def test_state_index_returns_the_nearest_state_inside_the_clock_window():
    names = features.FEATURE_NAMES
    base = {n: 0 for n in names}
    rows = [
        {**base, "t": 600, "gold_diff": 100},
        {**base, "t": 610, "gold_diff": 3000},
        {**base, "t": 900, "gold_diff": 100},
    ]
    states = pl.DataFrame(rows)
    index = state_index.build_index(states)
    query = states.select(names).to_numpy()[0].astype(float)

    found, _ = index.query(query, 620, k=5)

    assert sorted(found.tolist()) == [0, 1]  # row 2 is 280 s away
    assert found[0] == 0


def test_skirmish_needs_two_more_kills_and_reset_means_no_action():
    states = pl.DataFrame(
        {"game_id": ["G", "G"], "team_id": ["A", "B"], "enemy_id": ["B", "A"], "t": [300, 300]}
    )
    kills = pl.DataFrame(
        {"game_id": ["G"] * 3, "clock_s": [320, 330, 340], "killer_team_id": ["A", "A", "B"]}
    )
    objectives = pl.DataFrame(
        {
            "game_id": ["G"],
            "team_id": ["B"],
            "clock_s": [400],
            "objective": ["dragon"],
            "lane": [None],
        },
        schema_overrides={"lane": pl.String},
    )

    lab = actions.action_labels(states, objectives, kills)

    a, b = lab.row(0, named=True), lab.row(1, named=True)
    assert (a["skirmish"], b["skirmish"]) == (False, False)  # +1 for A is not enough
    assert (a["reset_farm"], b["dragon"], b["primary"]) == (True, True, "dragon")


def test_skirmish_is_not_fooled_by_unsigned_kill_counts():
    states = pl.DataFrame(
        {"game_id": ["G", "G"], "team_id": ["A", "B"], "enemy_id": ["B", "A"], "t": [300, 300]}
    )
    kills = pl.DataFrame(
        {"game_id": ["G"] * 3, "clock_s": [320, 330, 340], "killer_team_id": ["A", "A", "A"]}
    )
    objectives = pl.DataFrame(
        schema={
            "game_id": pl.String,
            "team_id": pl.String,
            "clock_s": pl.Int64,
            "objective": pl.String,
            "lane": pl.String,
        }
    )

    lab = actions.action_labels(states, objectives, kills)

    assert lab["skirmish"].to_list() == [True, False]


def test_policy_probabilities_cover_every_action_and_sum_to_one():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(300, 3))
    y = rng.integers(0, 3, 300)

    pol = policy.fit_policy(x, y, ["T"] * 300, with_teams=True, team_scale=0.1)
    p = pol.predict(x[:5], ["T", "T", "unseen", "T", "T"])

    assert p.shape == (5, len(actions.ACTIONS))
    assert np.allclose(p.sum(axis=1), 1.0)


def test_spike_bump_is_the_wp_change_around_the_spike():
    # Spike at 6:05: "before" = last frame >= 60 s earlier (5:00); "after" = first frame >= 90 s
    # later (7:35 rounds up to 8:00).
    states = pl.DataFrame({"game_id": ["G"] * 4, "team_id": ["A"] * 4, "t": [300, 360, 420, 480]})
    wp = np.array([0.50, 0.55, 0.58, 0.62])
    events = pl.DataFrame(
        {
            "game_id": ["G"],
            "team_id": ["A"],
            "champion": ["Ahri"],
            "role": ["mid"],
            "spike": ["level_6"],
            "clock_s": [365],
        }
    )

    out = spikes.spike_bumps(events, states, wp).row(0, named=True)

    assert out["wp_bump"] == pytest.approx(0.62 - 0.50)
    assert out["n"] == 1


def test_trigger_tables_give_win_after_per_follow_up_and_when_it_happens():
    import polars as pl

    from stratejaiz.ml.actions import ACTIONS, trigger_tables, trigger_team_tables

    zeros = {a: [0, 0, 0, 0] for a in ACTIONS}
    rows = pl.DataFrame(
        {
            "trigger": ["kill_top_before_10"] * 4,
            "team_id": ["a", "a", "b", "b"],
            "clock_s": [100, 200, 300, 400],
            "dwp": [0.02, 0.04, -0.02, 0.0],
            "win_after": [0.6, 0.7, 0.4, 0.5],
            **zeros,
            "dragon": [1, 1, 0, 0],
            "reset_farm": [0, 0, 1, 1],
        }
    )
    t = trigger_tables(rows).row(0, named=True)
    assert t["n"] == 4 and t["share_dragon"] == 0.5 and t["n_dragon"] == 2
    assert abs(t["win_dragon"] - 0.65) < 1e-9 and abs(t["win_reset_farm"] - 0.45) < 1e-9
    assert t["win_baron"] is None  # no game had that follow-up
    assert t["t_med"] == 250 and t["t_p25"] <= t["t_med"] <= t["t_p75"]
    teams = trigger_team_tables(rows).filter(pl.col("team_id") == "a").row(0, named=True)
    assert teams["n"] == 2 and teams["share_dragon"] == 1.0
