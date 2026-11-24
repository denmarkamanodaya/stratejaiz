"""Profile tables: champion_profiles (the chess "pieces") and player_dossiers (P4). Pure.

Both combine their own sufficient statistics with other finalised tables (matchups, power
spikes, ult usage, pools, jungle paths) at read time.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import hist_quantiles, low_data, to_bin, weighted, with_latest_names
from stratejaiz.stats.inputs import Silver, completed_buys, phase_of, players, zone_of_kill

EARLY_S = 600
LANE_WINDOW_S = 840
CLOCK_BIN = 30
LENGTH_BUCKETS = ((0, 1500, "<25"), (1500, 1920, "25-32"), (1920, 10**6, "32+"))
OWN_LANE = {"top": "top_lane", "mid": "mid_lane", "bot": "bot_lane", "support": "bot_lane"}
EPICS = ("dragon", "elder", "void_grub", "herald", "baron", "atakhan")
CR = ["champion", "role"]


def _length_bucket(duration: pl.Expr) -> pl.Expr:
    expr = pl.when(pl.lit(False)).then(pl.lit(None, dtype=pl.String))
    for lo, hi, label in LENGTH_BUCKETS:
        expr = expr.when((duration >= lo) & (duration < hi)).then(pl.lit(label))
    return expr


def _early_involvement(s: Silver) -> pl.DataFrame:
    """Kills + assists before 14:00 per player, and how many were outside the own lane."""
    k = zone_of_kill(s).filter(pl.col("clock_s") < LANE_WINDOW_S)
    inv = pl.concat(
        [
            k.select("game_id", "zone", pl.col("killer_id").alias("player_id")),
            k.select("game_id", "zone", pl.col("assists").alias("player_id")).explode("player_id"),
        ]
    )
    p = players(s).select("game_id", "player_id", "role")
    inv = inv.join(p, on=["game_id", "player_id"]).with_columns(
        off_lane=pl.col("zone") != pl.col("role").replace_strict(OWN_LANE, default=None)
    )
    return inv.group_by("game_id", "player_id").agg(
        pl.len().alias("early_ka"),
        pl.col("off_lane").fill_null(True).sum().alias("early_ka_off_lane"),
    )


def champion_profiles_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Per champion x role: damage/gold shares, early roaming, epic last hits, WR by game length."""
    p = players(s)
    team = p.group_by("game_id", "team_id").agg(
        pl.col("damage_dealt").sum().alias("team_dmg"),
        pl.col("damage_taken").sum().alias("team_taken"),
    )
    epics = s.objectives.filter(pl.col("objective").is_in(EPICS))
    lasthits = (
        epics.filter(pl.col("player_id").is_not_null())
        .group_by("game_id", "player_id")
        .len("epic_lasthits")
    )
    team_epics = epics.group_by("game_id", "team_id").len("team_epics")
    rows = (
        p.join(team, on=["game_id", "team_id"])
        .join(_early_involvement(s), on=["game_id", "player_id"], how="left")
        .join(lasthits, on=["game_id", "player_id"], how="left")
        .join(team_epics, on=["game_id", "team_id"], how="left")
        .with_columns(
            pl.col("early_ka", "early_ka_off_lane", "epic_lasthits", "team_epics").fill_null(0)
        )
        .with_columns(bucket=_length_bucket(pl.col("duration_s")))
    )
    main = rows.group_by("patch", *CR).agg(
        pl.len().alias("n"),
        pl.col("won").sum().alias("wins"),
        (pl.col("damage_dealt") / pl.col("team_dmg")).sum().alias("dmg_share_sum"),
        (pl.col("damage_taken") / pl.col("team_taken")).sum().alias("taken_share_sum"),
        (pl.col("damage_dealt") / pl.col("total_gold")).sum().alias("dmg_per_gold_sum"),
        pl.col("early_ka").sum(),
        pl.col("early_ka_off_lane").sum(),
        pl.col("epic_lasthits").sum(),
        pl.col("team_epics").sum(),
    )
    scaling = rows.group_by("patch", *CR, "bucket").agg(
        pl.len().alias("n"), pl.col("won").sum().alias("wins")
    )
    return {"profile_main": main, "profile_scaling": scaling}


def champion_profiles_final(
    suff: dict[str, pl.DataFrame],
    weights: pl.DataFrame,
    matchups_suff: pl.DataFrame,
    spikes: pl.DataFrame,
    ults: pl.DataFrame,
    champions: pl.DataFrame,
    ref_patch: str,
) -> pl.DataFrame:
    """One row per champion x role with lane strength, scaling, spikes, shares and R usage.

    Range and crowd control are not in GRID or Data Dragon's summary data; they are left out.
    """
    m = weighted(suff["profile_main"], weights, CR)
    lane = weighted(
        matchups_suff.select("patch", "champion", "role", "n_gd15", "gd15_sum"), weights, CR
    )
    lane = lane.select(*CR, (pl.col("gd15_sum_eff") / pl.col("n_gd15_eff")).alias("lane_gd15"))
    sc = (
        weighted(suff["profile_scaling"], weights, [*CR, "bucket"])
        .with_columns(wr=pl.col("wins_eff") / pl.col("n_eff"))
        .pivot(on="bucket", index=CR, values="wr")
    )
    sc = sc.rename({b: f"wr_{b}" for _, _, b in LENGTH_BUCKETS if b in sc.columns})
    sp = spikes.pivot(on="spike", index=CR, values="p50").rename(
        {"level_6": "level6_p50", "item_1": "item1_p50", "item_2": "item2_p50"}, strict=False
    )
    static = (
        champions.filter(pl.col("patch") == ref_patch)
        .select("champion", "damage_type")
        .unique("champion")
    )
    return (
        m.join(lane, on=CR, how="left")
        .join(sc, on=CR, how="left")
        .join(sp, on=CR, how="left")
        .join(ults.select("champion", "casts_per_game", "first_r_p50"), on="champion", how="left")
        .join(static, on="champion", how="left")
        .with_columns(
            wr=pl.col("wins") / pl.col("n"),
            damage_share=pl.col("dmg_share_sum_eff") / pl.col("n_eff"),
            taken_share=pl.col("taken_share_sum_eff") / pl.col("n_eff"),
            damage_per_gold=pl.col("dmg_per_gold_sum_eff") / pl.col("n_eff"),
            early_ka_per_game=pl.col("early_ka_eff") / pl.col("n_eff"),
            roam_share=pl.when(pl.col("early_ka_eff") > 0).then(
                pl.col("early_ka_off_lane_eff") / pl.col("early_ka_eff")
            ),
            epic_lasthit_share=pl.when(pl.col("team_epics_eff") > 0).then(
                pl.col("epic_lasthits_eff") / pl.col("team_epics_eff")
            ),
            low_data=low_data(pl.col("n")),
        )
        .select(
            *CR,
            "n",
            "n_eff",
            "wr",
            "lane_gd15",
            pl.col("^wr_.*$"),
            pl.col("^(level6|item1|item2)_p50$"),
            "damage_share",
            "taken_share",
            "damage_per_gold",
            "early_ka_per_game",
            "roam_share",
            "epic_lasthit_share",
            "casts_per_game",
            "first_r_p50",
            "damage_type",
            "low_data",
        )
        .sort(*CR)
    )


def player_dossiers_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Per player: early kills/deaths, death zones by phase, first item, first R and roam clocks.

    Only `dossier_games` keeps `player_name` (to pick the newest name on read); the other
    tables are keyed by player id alone.
    """
    p = players(s).select("game_id", "player_id", "player_name", "team_id", "role", "patch")
    keys = ["patch", "player_id"]
    k = zone_of_kill(s)
    early = (
        pl.concat(
            [
                k.filter(pl.col("clock_s") < EARLY_S).select(
                    "game_id",
                    pl.col("killer_id").alias("player_id"),
                    pl.lit(1).alias("k"),
                    pl.lit(0).alias("d"),
                ),
                k.filter(pl.col("clock_s") < EARLY_S).select(
                    "game_id",
                    pl.col("victim_id").alias("player_id"),
                    pl.lit(0).alias("k"),
                    pl.lit(1).alias("d"),
                ),
            ]
        )
        .group_by("game_id", "player_id")
        .agg(pl.col("k").sum().alias("early_kills"), pl.col("d").sum().alias("early_deaths"))
    )
    games = p.join(early, on=["game_id", "player_id"], how="left").with_columns(
        pl.col("early_kills", "early_deaths").fill_null(0)
    )
    deaths = (
        k.join(p, left_on=["game_id", "victim_id"], right_on=["game_id", "player_id"])
        .with_columns(phase=phase_of(pl.col("clock_s")))
        .rename({"victim_id": "player_id"})
    )
    first_item = (
        completed_buys(s)
        .filter(pl.col("order") == 1)
        .join(p.drop("patch"), on=["game_id", "player_id"])
    )
    first_r = (
        s.abilities.filter(pl.col("ability") == "r")
        .group_by("game_id", "player_id")
        .agg(pl.col("clock_s").min())
        .join(p, on=["game_id", "player_id"])
    )
    inv = (
        pl.concat(
            [
                k.select("game_id", "clock_s", "zone", pl.col("killer_id").alias("player_id")),
                k.select(
                    "game_id", "clock_s", "zone", pl.col("assists").alias("player_id")
                ).explode("player_id"),
            ]
        )
        .join(p, on=["game_id", "player_id"])
        .filter(
            pl.col("role").is_in(["mid", "support"]),
            pl.col("zone") != pl.col("role").replace_strict(OWN_LANE, default=None),
        )
        .group_by("game_id", "player_id", "patch")
        .agg(pl.col("clock_s").min())
    )
    return {
        "dossier_games": games.group_by(*keys, "player_name", "role").agg(
            pl.len().alias("n"), pl.col("early_kills").sum(), pl.col("early_deaths").sum()
        ),
        "dossier_death_zones": deaths.group_by(*keys, "phase", "zone").len("n"),
        "dossier_first_item": first_item.group_by(*keys, "item").len("n"),
        "dossier_first_r": first_r.group_by(
            *keys, to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")
        ).len("n"),
        "dossier_roam": inv.group_by(*keys, to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")).len(
            "n"
        ),
    }


def player_dossiers_final(
    suff: dict[str, pl.DataFrame],
    weights: pl.DataFrame,
    pools: pl.DataFrame,
    junglers: pl.DataFrame,
) -> pl.DataFrame:
    """One row per player: pool, comfort picks, signature first item, lane aggression, death
    zones by phase, R and roam timing, jungle start side and first gank lane (junglers).
    Grouped by player id; `player_name` is the newest name."""
    keys = ["player_id"]
    g = weighted(suff["dossier_games"], weights, [*keys, "role"]).sort("n", descending=True)
    main = (
        g.group_by(keys, maintain_order=True)
        .agg(
            pl.col("role").first().alias("main_role"),
            pl.col("n").sum(),
            pl.col("n_eff").sum(),
            pl.col("early_kills_eff").sum(),
            pl.col("early_deaths_eff").sum(),
        )
        .with_columns(
            early_kills_per_game=pl.col("early_kills_eff") / pl.col("n_eff"),
            early_deaths_per_game=pl.col("early_deaths_eff") / pl.col("n_eff"),
        )
    )
    comfort = (
        pools.filter(pl.col("n") >= 1)
        .sort("n_eff", descending=True)
        .group_by(keys, maintain_order=True)
        .agg(
            pl.col("pool_depth").first(),
            pl.struct("champion", "n", "wr").head(3).alias("comfort_picks"),
        )
    )
    dz = weighted(suff["dossier_death_zones"], weights, [*keys, "phase", "zone"]).sort(
        "n_eff", descending=True
    )
    dz = dz.group_by(*keys, "phase", maintain_order=True).agg(
        pl.col("zone").first(), pl.col("n").sum()
    )
    dz = (
        dz.with_columns(label=pl.format("{}: {} (n={})", "phase", "zone", "n"))
        .group_by(keys)
        .agg(pl.col("label").sort().alias("death_zone_by_phase"))
    )
    item = (
        weighted(suff["dossier_first_item"], weights, [*keys, "item"])
        .sort("n_eff", descending=True)
        .group_by(keys, maintain_order=True)
        .agg(pl.col("item").first().alias("signature_first_item"))
    )
    r = hist_quantiles(
        weighted(suff["dossier_first_r"], weights, [*keys, "bin"]), keys, CLOCK_BIN, (0.5,)
    )
    roam = hist_quantiles(
        weighted(suff["dossier_roam"], weights, [*keys, "bin"]), keys, CLOCK_BIN, (0.5,)
    )
    # `jungle_paths` is per team and player; a jungler who changed teams keeps the team row with
    # the most games, so the dossier stays one row per player.
    jg = junglers.sort("n", "team_id", descending=[True, False]).unique("player_id", keep="first")
    jg = jg.select(
        "player_id",
        pl.col("top_path").alias("jungle_top_path"),
        pl.col("^own_jungle_(top|bot)$"),
        pl.col("^first_gank_(top|mid|bot|p50)$"),
    )
    return (
        with_latest_names(main, suff["dossier_games"])
        .join(comfort, on=keys, how="left")
        .join(dz, on=keys, how="left")
        .join(item, on=keys, how="left")
        .join(r.select(*keys, pl.col("p50").alias("first_r_p50")), on=keys, how="left")
        .join(roam.select(*keys, pl.col("p50").alias("first_roam_p50")), on=keys, how="left")
        .join(jg, on="player_id", how="left")
        .with_columns(low_data=low_data(pl.col("n")))
        .drop("early_kills_eff", "early_deaths_eff")
        .sort("player_name")
    )
