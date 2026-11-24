"""Pipeline fixes from the 2026-11-24 analytics audit (docs/audit/2026-11-24-analytics-audit.md).

Each test pins one finding on small synthetic frames and fails if the fix is reverted. No real
data is read.
"""

import dataclasses

import polars as pl
import pytest

from stratejaiz.advise import dragons as advise_dragons
from stratejaiz.advise.context import Context
from stratejaiz.advise.dragons import _herald
from stratejaiz.advise.fights import fights_report
from stratejaiz.advise.vision import vision_report
from stratejaiz.model.zones import zone_of
from stratejaiz.stats import (
    core,
    curves,
    draft,
    fights,
    lane,
    maps,
    objectives,
    profiles,
    teams,
    vision,
)
from stratejaiz.stats.dragons import herald_tables
from stratejaiz.stats.inputs import Silver

PATCH = "16.1"
WEIGHTS = core.patch_weights([PATCH], PATCH)
OBJ_SCHEMA = {
    "game_id": pl.String,
    "clock_s": pl.Int64,
    "team_id": pl.String,
    "player_id": pl.String,
    "objective": pl.String,
    "subtype": pl.String,
    "lane": pl.String,
    "x": pl.Float64,
    "y": pl.Float64,
}
SPOT_SCHEMA = {
    "game_id": pl.String,
    "clock_s": pl.Int64,
    "player_id": pl.String,
    "team_id": pl.String,
    "x": pl.Float64,
    "y": pl.Float64,
}
KILL_SCHEMA = {
    "game_id": pl.String,
    "clock_s": pl.Int64,
    "killer_id": pl.String,
    "killer_team_id": pl.String,
    "victim_id": pl.String,
    "assists": pl.List(pl.String),
    "x": pl.Float64,
    "y": pl.Float64,
    "zone": pl.String,
}
PURCHASE_SCHEMA = {
    "game_id": pl.String,
    "clock_s": pl.Int64,
    "player_id": pl.String,
    "team_id": pl.String,
    "item_id": pl.String,
    "item": pl.String,
    "kind": pl.String,
}
ITEM_MAP_SCHEMA = {"patch": pl.String, "grid_name": pl.String, "class": pl.String, "cost": pl.Int64}
RED_BUFF_RED = (7020.0, 10790.0)  # the red side's red buff (top-side jungle), on the map


def _silver(**tables: pl.DataFrame) -> Silver:
    """A Silver with the given tables; every other table is an empty frame (unused)."""
    names = [f.name for f in dataclasses.fields(Silver)]
    return Silver(**{n: tables.get(n, pl.DataFrame()) for n in names})


def _games(durations: dict[str, int], winner: str = "A") -> pl.DataFrame:
    ids = list(durations)
    return pl.DataFrame(
        {
            "game_id": ids,
            "series_id": ["S"] * len(ids),
            "game_number": list(range(1, len(ids) + 1)),
            "duration_s": list(durations.values()),
            "blue_team_id": ["A"] * len(ids),
            "red_team_id": ["B"] * len(ids),
            "patch": [PATCH] * len(ids),
            "winner_team_id": [winner] * len(ids),
        }
    )


def _top_laners(game_ids: list[str]) -> pl.DataFrame:
    rows = []
    for g in game_ids:
        rows.append((g, "A", "blue", "a1", "Alpha", "Aatrox", "top", True))
        rows.append((g, "B", "red", "b1", "Bravo", "Gnar", "top", False))
    cols = ["game_id", "team_id", "side", "player_id", "player_name", "champion", "role", "won"]
    return pl.DataFrame(rows, schema=cols, orient="row")


def _ctx(gold: dict[str, pl.DataFrame]) -> Context:
    return Context(
        engine=None,
        m2=None,
        gold=gold,
        duo=pl.DataFrame(),
        triggers=pl.DataFrame(),
        team_names={"A": "Team A", "B": "Team B"},
    )


# -- H6: item ownership never exceeds the games still running -----------------------------


def _inventory_silver() -> Silver:
    purchases = pl.DataFrame(
        [(g, 60, "a1", "A", "1", "Sword", "buy") for g in ("G1", "G2")],
        schema=PURCHASE_SCHEMA,
        orient="row",
    )
    items = pl.DataFrame(
        [(PATCH, "Sword", "completed", 3000)], schema=ITEM_MAP_SCHEMA, orient="row"
    )
    return _silver(
        games=_games({"G1": 600, "G2": 1200}),
        participants=_top_laners(["G1", "G2"]),
        purchases=purchases,
        item_map=items,
    )


def test_item_share_counts_only_games_still_running_and_never_exceeds_one():
    suff = curves.inventory_suff(_inventory_silver())

    out = curves.inventory_final(suff, WEIGHTS, by_enemy=False)

    at_900 = out.filter(pl.col("champion") == "Aatrox", pl.col("t") == 900).row(0, named=True)
    assert (at_900["n"], at_900["games"], at_900["share"]) == (1, 1, pytest.approx(1.0))
    assert out["share"].max() <= 1.0


# -- M2: whole-number medians are a whole number ------------------------------------------


def test_items_owned_median_is_a_whole_number_of_items():
    suff = curves.inventory_suff(_inventory_silver())

    out = curves.inventory_final(suff, WEIGHTS, by_enemy=False)

    at_900 = out.filter(pl.col("champion") == "Aatrox", pl.col("t") == 900)
    assert at_900["items_owned_p50"].to_list() == [1.0]


def test_level_median_is_level_one_when_every_player_is_level_one():
    suff = pl.DataFrame(
        {"patch": [PATCH], "champion": ["Ahri"], "role": ["mid"], "t": [0], "bin": [1], "n": [12]}
    )

    out = curves.level_curves_final(suff, WEIGHTS).row(0, named=True)

    assert (out["p25"], out["p50"], out["p75"]) == (1.0, 1.0, 1.0)


def test_discrete_quantile_returns_the_bin_where_the_cumulative_count_reaches_it():
    hist = pl.DataFrame(
        {"k": ["a"] * 3, "bin": [1, 2, 3], "n": [3, 5, 2], "n_eff": [3.0, 5.0, 2.0]}
    )

    q = core.hist_quantiles(hist, ["k"], 1.0, discrete=True).row(0, named=True)

    assert (q["p25"], q["p50"], q["p75"]) == (1.0, 2.0, 2.0)


# -- L14: level 6 from the 5th level-up event ---------------------------------------------


def test_level_six_spike_uses_the_fifth_level_up_clock_not_the_next_frame():
    ups = pl.DataFrame(
        {"game_id": ["G1"] * 5, "clock_s": [437, 100, 200, 300, 400], "player_id": ["a1"] * 5}
    )
    s = _silver(
        games=_games({"G1": 1200}),
        participants=_top_laners(["G1"]),
        level_ups=ups,
        purchases=pl.DataFrame(schema=PURCHASE_SCHEMA),
        item_map=pl.DataFrame(schema=ITEM_MAP_SCHEMA),
    )

    out = curves.power_spikes_suff(s).filter(pl.col("spike") == "level_6")

    assert out.select("champion", "bin", "n").rows() == [("Aatrox", 437 // 30, 1)]


# -- H7: red Herald drops keep their lane and convert on the same lane ---------------------


def _herald_silver() -> Silver:
    top = (1000.0, 12000.0)  # top lane, near the red side
    heralds = pl.DataFrame(
        [("G1", 960, "b1", "B", *top), ("G1", 980, "a1", "A", *top)],
        schema=SPOT_SCHEMA,
        orient="row",
    )
    obj = pl.DataFrame(
        [
            ("G1", 900, "B", None, "herald", None, None, None, None),
            ("G1", 1000, "B", None, "plate", None, "top", None, None),
        ],
        schema=OBJ_SCHEMA,
        orient="row",
    )
    return _silver(games=_games({"G1": 1600}), heralds=heralds, objectives=obj)


def test_red_herald_drop_in_top_lane_is_labelled_top_and_converts_on_a_top_plate():
    out = herald_tables(_herald_silver())["herald_drops"]

    red = out.filter(pl.col("team_id") == "B").select("lane", "drops", "converted").rows()
    blue = out.filter(pl.col("team_id") == "A").select("lane", "drops").rows()
    assert red == [("top", 1, 1)]
    assert blue == [("top", 1)]


def test_red_herald_point_round_trips_to_the_physical_spot():
    tables = herald_tables(_herald_silver())

    points = _herald(_ctx(tables), "B", mirror=True)["points"]

    assert len(points) == 1
    assert zone_of(points[0]["x"], points[0]["y"]) == "top_lane"
    assert abs(points[0]["x"] - 1000) <= maps.HEX_WIDTH and abs(points[0]["y"] - 12000) <= 500


# -- M13: red wards and fights keep their lane side --------------------------------------


def _ward_silver() -> Silver:
    wards = pl.DataFrame([("G1", 300, "b1", "B", *RED_BUFF_RED)], schema=SPOT_SCHEMA, orient="row")
    return _silver(games=_games({"G1": 1600}), participants=_top_laners(["G1"]), wards=wards)


def test_red_ward_in_its_top_side_jungle_stays_top_side_in_the_team_view():
    p = vision.placements(_ward_silver())

    assert p.select("team_id", "zone_rel").rows() == [("B", "own_jungle_top")]


def test_red_ward_map_round_trips_to_the_physical_spot_with_the_right_name():
    ctx = _ctx(vision.vision_tables(_ward_silver()))

    laning = vision_report(ctx, "B", "red")["phases"][0]

    (hexagon,) = laning["hexes"]
    assert zone_of(hexagon["x"], hexagon["y"]) == "jungle_red_top"
    assert abs(hexagon["x"] - RED_BUFF_RED[0]) <= maps.HEX_WIDTH
    assert laning["spots"][0]["label"] == "near their red buff"


def _fight_silver() -> Silver:
    spots = [(1000.0, 12000.0), (1100.0, 12100.0), (1200.0, 11900.0)]  # top lane, red side
    kills = pl.DataFrame(
        [("G1", 600 + 5 * i, "b1", "B", "a1", [], x, y, None) for i, (x, y) in enumerate(spots)],
        schema=KILL_SCHEMA,
        orient="row",
    )
    return _silver(
        games=_games({"G1": 1600}),
        participants=_top_laners(["G1"]),
        kills=kills,
        objectives=pl.DataFrame(schema=OBJ_SCHEMA),
        respawns=pl.DataFrame(
            schema={"game_id": pl.String, "clock_s": pl.Int64, "player_id": pl.String}
        ),
    )


def test_red_top_lane_fight_stays_in_top_lane_in_the_team_view():
    per = fights.fights(_fight_silver()).filter(pl.col("team_id") == "B")

    assert [zone_of(x, y) for x, y in per.select("rx", "ry").rows()] == ["top_lane"]


def test_red_fight_map_round_trips_to_the_physical_spot():
    s = _fight_silver()
    gold = fights.fight_tables(s) | {
        "baron_conversion": pl.DataFrame(schema={"team_id": pl.String, "role": pl.String}),
        "baron_first": pl.DataFrame(schema={"team_id": pl.String}),
        "ward_summary": pl.DataFrame(schema={"team_id": pl.String, "games": pl.Int64}),
    }

    (hexagon,) = fights_report(_ctx(gold), "B", "red")["hexes"]

    assert zone_of(hexagon["x"], hexagon["y"]) == "top_lane"
    assert abs(hexagon["x"] - 1100) <= maps.HEX_WIDTH and abs(hexagon["y"] - 12000) <= 500


# -- H3 and M1: lead counts exported; short games stay out of later gold diffs -------------


def _team_silver() -> Silver:
    # G1 runs past 25:00 with A ahead 3,000 at 15:00; G2 ends at 21:40 with A behind 2,500.
    rows = []
    for g, ticks, lead in (("G1", (600, 900, 1200, 1500), 3000), ("G2", (600, 900, 1200), -2500)):
        for t in ticks:
            rows += [(g, "A", t, 20000 + lead), (g, "B", t, 20000)]
    frames = pl.DataFrame(rows, schema=["game_id", "team_id", "t", "gold"], orient="row")
    obj = pl.DataFrame(
        [("G1", 800, "A", None, "tower", "1", "top", None, None)], schema=OBJ_SCHEMA, orient="row"
    )
    sd = pl.DataFrame({"game_id": ["G1", "G2"], "picks": [["Aatrox", "Gnar"]] * 2})
    return _silver(
        games=_games({"G1": 1600, "G2": 1300}),
        participants=_top_laners(["G1", "G2"]),
        team_frames=frames,
        kills=pl.DataFrame(schema=KILL_SCHEMA),
        objectives=obj,
        series_draft=sd,
    )


def test_gold_diff_after_a_game_ended_stays_out_of_the_mean_and_its_n():
    summary = teams.team_suff(_team_silver())["team_summary"]

    a = summary.filter(pl.col("team_id") == "A").row(0, named=True)

    assert (a["n_gd25"], a["gd25_sum"]) == (1, 3000)
    assert (a["n_gd15"], a["gd15_sum"]) == (2, 500)


def test_team_tables_export_the_raw_games_led_and_trailed_at_15():
    suff = teams.team_suff(_team_silver())
    tw = pl.DataFrame({"team_id": ["A", "B"], "patch": [PATCH] * 2, "w": [1.0, 1.0]})

    tend = teams.team_tendencies_final(suff, tw).filter(pl.col("team_id") == "A")
    ident = teams.team_identity_final(suff, tw, PATCH).filter(pl.col("team_id") == "A")

    cols = ["lead15_games", "lead15_wins", "behind15_games", "behind15_wins"]
    assert tend.select(cols).rows() == [(1, 1, 1, 1)]
    assert ident.select(cols).rows() == [(1, 1, 1, 1)]
    assert ident["gd25"].to_list() == [pytest.approx(3000.0)]


# -- H9: matchup, baseline and item-lift rates use raw counts ------------------------------


def _old_heavy(extra: dict[str, list]) -> pl.DataFrame:
    # Season 15 holds 18 of 20 wins; the newest patch holds one loss. Weighting would leave
    # the 15.1 games with ~0 weight.
    return pl.DataFrame(
        {"patch": ["15.1", "16.17"], "n": [20, 1], "wins": [18, 0], **extra},
        schema_overrides={"n": pl.Int64, "wins": pl.Int64},
    )


OLD_WEIGHTS = core.patch_weights(["15.1", "16.17"], "16.17")
RAW_SHRUNK = (18 + 10 * 0.5) / (21 + 10)


def test_baseline_win_rate_is_shrunk_on_raw_counts():
    picks = _old_heavy({"champion": ["Ahri"] * 2, "role": ["mid"] * 2})
    suff = {
        "baseline_picks": picks,
        "baseline_bans": pl.DataFrame({"patch": ["16.17"], "champion": ["Ahri"], "bans": [0]}),
        "patch_games": pl.DataFrame({"patch": ["15.1", "16.17"], "games": [20, 1]}),
    }

    out = lane.baseline_final(suff, OLD_WEIGHTS).row(0, named=True)

    assert out["wr_shrunk"] == pytest.approx(RAW_SHRUNK)


def test_matchup_rate_interval_and_lane_means_use_raw_counts():
    sums = {}
    for c in ("gd10", "gd15", "xpd15"):
        sums |= {f"n_{c}": [20, 1], f"{c}_sum": [4000, -900], f"{c}_sq": [0, 0]}
    lanes = {k: [0, 0] for k in ("lane_kills", "lane_deaths", "fb_for", "fb_against")}
    keys = {"role": ["mid"] * 2, "champion": ["Ahri"] * 2, "enemy": ["Zed"] * 2}
    suff = _old_heavy(keys | sums | lanes)
    baseline = pl.DataFrame({"champion": ["Ahri"], "role": ["mid"], "wr_shrunk": [0.5]})

    out = lane.matchups_final(suff, baseline, OLD_WEIGHTS).row(0, named=True)

    a, b = 18 + 5, 21 - 18 + 5  # raw Beta posterior
    sd = (a * b / ((a + b) ** 2 * (a + b + 1))) ** 0.5
    assert out["wr_shrunk"] == pytest.approx(RAW_SHRUNK)
    assert out["ci80_low"] == pytest.approx(RAW_SHRUNK - core.Z80 * sd)
    assert out["gd10"] == pytest.approx((4000 - 900) / 21)
    assert out["n_eff"] < 2  # weights are still stored for reference


def test_item_lift_rate_is_shrunk_on_raw_counts():
    keys = {"role": ["mid"] * 2, "champion": ["Ahri"] * 2, "enemy": ["Zed"] * 2}
    suff = _old_heavy(keys | {"item": ["Sword"] * 2})
    matchups = pl.DataFrame(
        {"role": ["mid"], "champion": ["Ahri"], "enemy": ["Zed"], "wr_shrunk": [0.5]}
    )

    out = lane.item_lift_final(suff, matchups, OLD_WEIGHTS).row(0, named=True)

    assert out["wr_with"] == pytest.approx(RAW_SHRUNK)


# -- L13: a renamed player stays one row ----------------------------------------------------


def test_renamed_player_keeps_one_pool_row_with_the_newest_name():
    suff = pl.DataFrame(
        {
            "patch": ["16.1", "16.2"],
            "player_id": ["p1", "p1"],
            "player_name": ["OldName", "NewName"],
            "team_id": ["A", "A"],
            "champion": ["Ahri", "Ahri"],
            "role": ["mid", "mid"],
            "n": [5, 4],
            "wins": [3, 2],
        }
    )

    out = draft.player_pools_final(suff, core.entity_weights(suff, "player_id"))

    assert out.select("player_id", "player_name", "champion", "n", "wins").rows() == [
        ("p1", "NewName", "Ahri", 9, 5)
    ]


def test_renamed_jungler_keeps_one_location_row_with_the_newest_name():
    suff = pl.DataFrame(
        {
            "patch": ["16.1", "16.2"],
            "team_id": ["A", "A"],
            "player_id": ["j1", "j1"],
            "player_name": ["OldName", "NewName"],
            "t": [90, 90],
            "zone_rel": ["own_jungle_top", "own_jungle_top"],
            "n": [3, 2],
        }
    )

    out = maps.jungler_location_final(suff, core.entity_weights(suff, "player_id"), by="player")

    assert out.select("player_id", "player_name", "t", "n").rows() == [("j1", "NewName", 90, 5)]


# -- I5: first-take low-data flag on team games ---------------------------------------------


def test_first_take_rate_low_data_uses_team_games_not_first_takes():
    hist = pl.DataFrame({"patch": [PATCH], "objective": ["baron"], "bin": [50], "n": [3]})
    suff = {
        "objective_first_hist": hist,
        "objective_first_team_hist": hist.with_columns(team_id=pl.lit("A")),
        "team_games": pl.DataFrame({"patch": [PATCH], "team_id": ["A"], "n": [20]}),
    }
    tw = pl.DataFrame({"team_id": ["A"], "patch": [PATCH], "w": [1.0]})

    out = objectives.objective_windows_final(suff, WEIGHTS, tw)

    team = out.filter(pl.col("team_id") == "A").row(0, named=True)
    assert (team["n"], team["games"], team["low_data"]) == (3, 20, False)
    assert team["first_rate"] == pytest.approx(3 / 20)


# -- L15: the dragon thresholds live only in Settings -------------------------------------


def test_dragon_thresholds_are_not_copied_out_of_settings():
    assert not hasattr(advise_dragons, "FIGHT_FOR")
    assert not hasattr(advise_dragons, "GIVE_UP")


def test_dossier_is_one_row_per_player_even_after_a_rename_and_a_team_move():
    def table(extra: dict[str, list], n: list[int]) -> pl.DataFrame:
        base = {"patch": ["16.1", "16.2"], "player_id": ["j1", "j1"], "n": n}
        return pl.DataFrame(base | extra)

    suff = {
        "dossier_games": table(
            {
                "player_name": ["OldName", "NewName"],
                "role": ["jungle"] * 2,
                "early_kills": [1, 1],
                "early_deaths": [0, 0],
            },
            [4, 6],
        ),
        "dossier_death_zones": table({"phase": ["0-6"] * 2, "zone": ["top_lane"] * 2}, [1, 1]),
        "dossier_first_item": table({"item": ["Sword"] * 2}, [4, 6]),
        "dossier_first_r": table({"bin": [12, 13]}, [4, 6]),
        "dossier_roam": table({"bin": [10, 11]}, [1, 1]),
    }
    weights = core.entity_weights(suff["dossier_games"], "player_id")
    pools = pl.DataFrame(
        {
            "player_id": ["j1"],
            "player_name": ["NewName"],
            "champion": ["Vi"],
            "n": [10],
            "n_eff": [10.0],
            "wr": [0.5],
            "pool_depth": [1],
        }
    )
    junglers = pl.DataFrame(
        {
            "team_id": ["A", "B"],
            "player_id": ["j1", "j1"],
            "n": [4, 6],
            "top_path": ["path A", "path B"],
        }
    )

    out = profiles.player_dossiers_final(suff, weights, pools, junglers)

    assert out.select("player_id", "player_name", "n", "jungle_top_path").rows() == [
        ("j1", "NewName", 10, "path B")
    ]
