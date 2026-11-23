"""Gold-layer rules on synthetic data (P4 exit), plus the mergeability property on real silver.

Synthetic tests: shrinkage, histogram quantiles, the item-lift support guard, Fearless pool
depletion over a 5-game series, entity patch weights. The merge property runs only when
`var/silver` exists and checks counts, never prints rows.
"""

import os
from pathlib import Path

import polars as pl
import pytest

from stratejaiz.config import load_config
from stratejaiz.model import silver as silver_model
from stratejaiz.stats import core, curves, draft, lane, meta


def test_shrinkage_pulls_a_one_game_matchup_toward_the_prior():
    frame = pl.DataFrame({"wins": [1.0, 60.0], "n": [1.0, 100.0], "prior": [0.45, 0.45]})

    out = frame.select(core.shrunk_rate(pl.col("wins"), pl.col("n"), pl.col("prior")).alias("r"))

    one_game, hundred = out["r"].to_list()
    assert one_game == pytest.approx((1 + 10 * 0.45) / 11)
    assert abs(one_game - 0.45) < abs(1.0 - 0.45) / 5
    assert hundred == pytest.approx((60 + 4.5) / 110)


def test_interval_narrows_with_more_games():
    frame = pl.DataFrame({"wins": [5.0, 500.0], "n": [10.0, 1000.0], "prior": [0.5, 0.5]})
    lo, hi = core.ci80(pl.col("wins"), pl.col("n"), pl.col("prior"))

    widths = frame.select((hi - lo).alias("w"))["w"].to_list()

    assert widths[1] < widths[0] / 5


def test_quantiles_from_a_histogram_match_known_uniform_data():
    # 100 values spread evenly over [0, 1000): ten bins of width 100 with 10 each.
    hist = pl.DataFrame(
        {"k": ["a"] * 10, "bin": list(range(10)), "n": [10] * 10, "n_eff": [10.0] * 10}
    )

    q = core.hist_quantiles(hist, ["k"], 100.0).row(0, named=True)

    assert (q["p25"], q["p50"], q["p75"]) == pytest.approx((250.0, 500.0, 750.0))
    assert q["n"] == 100


def test_patch_weights_halve_every_three_patches_across_seasons():
    w = core.patch_weights(["16.17", "16.14", "16.11", "15.24"], "16.17")

    got = dict(zip(w["patch"], w["w"], strict=True))
    assert got["16.17"] == 1.0
    assert got["16.14"] == pytest.approx(0.5)
    assert got["16.11"] == pytest.approx(0.25)
    assert got["15.24"] == pytest.approx(0.5 ** (17 / 3))  # 15.24 -> 16.17 is 17 patches


def test_entity_weights_start_from_each_teams_own_newest_patch():
    presence = pl.DataFrame({"team_id": ["old", "old", "new"], "patch": ["15.10", "15.7", "16.17"]})

    w = core.entity_weights(presence, "team_id").sort("team_id", "patch")

    assert w.rows() == [("new", "16.17", 1.0), ("old", "15.10", 1.0), ("old", "15.7", 0.5)]


def test_item_lift_is_null_below_minimum_support():
    keys = {"role": ["mid", "mid"], "champion": ["Azir", "Azir"], "enemy": ["Ahri", "Ahri"]}
    suff = pl.DataFrame(
        {
            **keys,
            "patch": ["16.1", "16.1"],
            "item": ["Rare", "Common"],
            "n": [7, 20],
            "wins": [7, 15],
        }
    )
    matchups = pl.DataFrame(
        {"role": ["mid"], "champion": ["Azir"], "enemy": ["Ahri"], "wr_shrunk": [0.5]}
    )
    weights = pl.DataFrame({"patch": ["16.1"], "w": [1.0]})

    out = {r["item"]: r for r in lane.item_lift_final(suff, matchups, weights).to_dicts()}

    assert out["Rare"]["lift"] is None and out["Rare"]["below_support"]
    assert out["Common"]["lift"] == pytest.approx(((15 + 5) / 30) / 0.5)


def test_fearless_pool_depletes_over_a_five_game_series():
    games = pl.DataFrame(
        {
            "game_id": [f"G{i}" for i in range(1, 6)],
            "series_id": ["S"] * 5,
            "game_number": [1, 2, 3, 4, 5],
            "blue_team_id": ["A"] * 5,
        }
    )
    picks = [
        ["Azir", "Vi"],
        ["Orianna", "Sejuani"],
        ["Taliyah", "Xin Zhao"],
        ["Ahri", "Nidalee"],
        ["Corki", "Lee Sin"],
    ]
    rows = [
        {"game_id": f"G{g}", "seq": i + 1, "team_id": "A", "action": "pick", "champion": c}
        for g, cs in enumerate(picks, 1)
        for i, c in enumerate(cs)
    ]
    series = silver_model.series_draft(games, pl.DataFrame(rows)).sort("game_number")
    pools = pl.DataFrame(
        {
            "player_id": ["mid"] * 5,
            "champion": ["Azir", "Orianna", "Taliyah", "Ahri", "Corki"],
            "n_eff": [5.0, 4.0, 3.0, 2.0, 1.0],
        }
    )

    unlocked = [
        draft.unlocked_pool(pools, "mid", locked)["champion"].to_list()
        for locked in series["fearless_locked"].to_list()
    ]

    assert unlocked == [
        ["Azir", "Orianna", "Taliyah", "Ahri", "Corki"],
        ["Orianna", "Taliyah", "Ahri", "Corki"],
        ["Taliyah", "Ahri", "Corki"],
        ["Ahri", "Corki"],
        ["Corki"],
    ]


def test_merge_adds_additive_columns_by_key():
    a = pl.DataFrame({"k": ["x", "y"], "n": [1, 2], "wins": [1, 0]})
    b = pl.DataFrame({"k": ["x"], "n": [3], "wins": [2]})

    assert core.merge(a, b, ["k"]).rows() == [("x", 4, 3), ("y", 2, 0)]


_SILVER = load_config(os.environ).var_dir / "silver" / "games.parquet"


@pytest.mark.skipif(not Path(_SILVER).exists(), reason="var/silver not built")
@pytest.mark.parametrize(
    ("name", "suff_fn", "keys"),
    [
        ("matchups", lane.matchups_suff, ["patch", "role", "champion", "enemy"]),
        ("gold_curves", curves.gold_curves_suff, ["patch", "champion", "role", "t", "bin"]),
        ("item_timing", curves.item_timing_suff, ["patch", "champion", "role", "item", "bin"]),
    ],
)
def test_merging_two_halves_equals_the_batch_build(name, suff_fn, keys):
    from stratejaiz.stats.inputs import subset
    from stratejaiz.stats.load import load_silver

    s = load_silver(load_config(os.environ).var_dir)
    ids = sorted(s.games["game_id"].to_list())
    half_a, half_b = subset(s, ids[::2]), subset(s, ids[1::2])

    merged = core.merge(suff_fn(half_a), suff_fn(half_b), keys)
    batch = suff_fn(s).sort(keys).select(merged.columns)

    assert merged.height == batch.height, name
    assert merged.equals(batch.cast(merged.schema)), name


def test_champion_stats_count_picks_wins_bans_and_roles_per_patch():
    games = pl.DataFrame({"game_id": ["G1", "G2", "G3"], "patch": ["16.1", "16.1", "16.2"]})
    participants = pl.DataFrame(
        {
            "game_id": ["G1", "G1", "G2", "G3"],
            "champion": ["Azir", "Vi", "Azir", "Azir"],
            "role": ["mid", "jungle", "mid", "top"],
            "won": [True, False, False, True],
        }
    )
    actions = pl.DataFrame(
        {
            "game_id": ["G1", "G2", "G3", "G3"],
            "action": ["ban", "ban", "ban", "pick"],
            "champion": ["Vi", "Graves", "Vi", "Azir"],
        }
    )

    stats = meta.champion_stats_table(games, participants, actions)
    rows = {(r["patch"], r["champion"]): r for r in stats.to_dicts()}
    per_patch = dict(meta.patch_games_table(games).rows())

    assert (rows[("16.1", "Azir")]["picks"], rows[("16.1", "Azir")]["wins"]) == (2, 1)
    assert rows[("16.1", "Azir")]["picks_mid"] == 2
    assert (rows[("16.1", "Vi")]["picks"], rows[("16.1", "Vi")]["bans"]) == (1, 1)
    assert (rows[("16.1", "Graves")]["picks"], rows[("16.1", "Graves")]["bans"]) == (0, 1)
    assert rows[("16.2", "Azir")]["picks_top"] == 1
    assert per_patch == {"16.1": 2, "16.2": 1}


def test_team_champion_stats_split_own_bans_from_opponents_bans():
    games = pl.DataFrame({"game_id": ["G1", "G2", "G3"], "patch": ["16.1"] * 3})
    participants = pl.DataFrame(
        {
            "game_id": ["G1", "G1", "G2", "G2", "G3", "G3"],
            "team_id": ["A", "B", "A", "C", "B", "C"],
            "champion": ["Ezreal", "Vi", "Ezreal", "Azir", "Ezreal", "Vi"],
            "won": [True, False, True, False, False, True],
        }
    )
    actions = pl.DataFrame(
        {
            "game_id": ["G1", "G2", "G3"],
            "team_id": ["B", "A", "C"],
            "action": ["ban", "ban", "ban"],
            "champion": ["Azir", "Vi", "Ezreal"],
        }
    )

    rows = {
        (r["team_id"], r["champion"]): r
        for r in meta.team_champion_stats_table(games, participants, actions).to_dicts()
    }

    assert (rows[("A", "Ezreal")]["picks"], rows[("A", "Ezreal")]["wins"]) == (2, 2)
    assert rows[("B", "Ezreal")]["bans_against"] == 1  # C banned it in B's game
    assert rows[("A", "Vi")]["bans_by_team"] == 1
    assert rows[("C", "Vi")]["bans_against"] == 1  # A banned Vi in C's game
    assert rows[("A", "Azir")]["bans_against"] == 1  # B banned Azir in A's game


def test_org_matchups_sum_games_gold_lead_and_first_objectives_per_side():
    games = pl.DataFrame(
        {
            "game_id": ["G1", "G2"],
            "patch": ["16.1", "16.1"],
            "duration_s": [1800, 2400],
            "winner_team_id": ["A", "B"],
            "blue_team_id": ["A", "B"],
            "red_team_id": ["B", "A"],
        }
    )
    participants = pl.DataFrame(
        {
            "game_id": ["G1", "G1", "G2", "G2"],
            "team_id": ["A", "B", "B", "A"],
            "player_id": ["a1", "b1", "b1", "a1"],
            "player_name": ["Ace", "Bee", "Bee", "Ace"],
            "role": ["mid"] * 4,
            "champion": ["Azir", "Ahri", "Ahri", "Azir"],
            "won": [True, False, True, False],
            "kills": [5, 2, 4, 1],
            "deaths": [2, 5, 1, 4],
        }
    )
    frames = pl.DataFrame(
        {
            "game_id": ["G1", "G1", "G2", "G2", "G1"],
            "team_id": ["A", "B", "B", "A", "A"],
            "t": [900, 900, 900, 900, 870],
            "gold": [25000, 24000, 26000, 23500, 1],
        }
    )
    objectives = pl.DataFrame(
        {
            "game_id": ["G1", "G1", "G2"],
            "clock_s": [600, 400, 500],
            "team_id": ["A", "B", "A"],
            "objective": ["dragon", "dragon", "baron"],
        }
    )

    rows = {
        (r["team_id"], r["side"]): r
        for r in meta.org_matchups_table(games, participants, frames, objectives).to_dicts()
    }
    rosters = meta.org_rosters_table(games, participants)

    a_blue, a_red = rows[("A", "blue")], rows[("A", "red")]
    assert (a_blue["games"], a_blue["wins"], a_red["wins"]) == (1, 1, 0)
    assert a_blue["gd15_sum"] == 1000 and a_red["gd15_sum"] == -2500  # frame at 15:00 only
    assert (
        a_blue["first_dragon"] == 0 and rows[("B", "red")]["first_dragon"] == 1
    )  # B took it first
    assert a_red["first_baron"] == 1
    assert (a_blue["kills_sum"], a_blue["deaths_sum"]) == (5, 2)
    assert rosters.filter(pl.col("team_id") == "A")["games"].to_list() == [2]


def test_team_role_champions_count_picks_per_role():
    games = pl.DataFrame({"game_id": ["G1", "G2"], "patch": ["16.1", "16.2"]})
    participants = pl.DataFrame(
        {
            "game_id": ["G1", "G2", "G2"],
            "team_id": ["A", "A", "A"],
            "role": ["mid", "mid", "top"],
            "champion": ["Azir", "Azir", "Gnar"],
            "won": [True, False, False],
        }
    )

    rows = meta.team_role_champions_table(games, participants)

    azir = rows.filter(pl.col("champion") == "Azir")
    assert azir["picks"].sum() == 2 and azir["wins"].sum() == 1
    assert rows.filter(pl.col("champion") == "Gnar")["role"].to_list() == ["top"]
