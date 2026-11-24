"""Lane tables: champ_role_baseline, matchups, item_lift, lane_depth_risk (P4). Pure.

Each table has `<name>_suff(silver)` (mergeable sufficient statistics, keyed by grain + patch)
and `<name>_final(suff, weights, ...)` (derived values on read).

Win rates, their 80% intervals, lane means and item lift use raw counts (owner ruling on audit
H9, as D-123 did for synergy): the shown n and wins then reconcile with the shown rate. Patch
weighting left season 15 with ~2% of the weight, so weighted rates collapsed to the prior while
n showed every game. `n_eff` is still stored; pick, ban and presence rates stay patch-weighted.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import ci80, hist_quantiles, low_data, shrunk_rate, to_bin, weighted
from stratejaiz.stats.inputs import (
    Silver,
    completed_buys,
    frame_at,
    lane_depth,
    lane_pairs,
    phase_of,
    players,
    zone_of_kill,
)

LANE_WINDOW_S = 840
ITEM_LIFT_MIN_SUPPORT = 8
DEPTH_BIN = 0.02
SAFE_LINE_DEATH_SHARE = 0.6  # D-37: depth past which 60% of deaths happen
ROLE_LANE = {"top": "top_lane", "mid": "mid_lane", "bot": "bot_lane", "support": "bot_lane"}

BASELINE_KEYS = ["champion", "role"]
MATCHUP_KEYS = ["role", "champion", "enemy"]


# -- champ_role_baseline -------------------------------------------------------------------


def baseline_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Picks/wins per champion x role, bans per champion and games per patch."""
    p = players(s)
    picks = p.group_by("patch", *BASELINE_KEYS).agg(
        pl.len().alias("n"), pl.col("won").sum().alias("wins")
    )
    g = s.games.filter(pl.col("patch").is_not_null()).select("game_id", "patch")
    bans = (
        s.series_draft.select("game_id", "bans")
        .explode("bans")
        .join(g, on="game_id")
        .group_by("patch", pl.col("bans").alias("champion"))
        .len("bans")
        .filter(pl.col("champion").is_not_null())
    )
    games = g.group_by("patch").len("games")
    return {"baseline_picks": picks, "baseline_bans": bans, "patch_games": games}


def baseline_final(suff: dict[str, pl.DataFrame], weights: pl.DataFrame) -> pl.DataFrame:
    """WR raw and shrunk (toward 50%, raw counts), patch-weighted pick, ban and presence rates
    per champion x role."""
    picks = weighted(suff["baseline_picks"], weights, BASELINE_KEYS)
    bans = weighted(suff["baseline_bans"], weights, ["champion"])
    games_eff = weighted(suff["patch_games"].with_columns(k=pl.lit(1)), weights, ["k"])["games_eff"]
    games_eff = float(games_eff[0]) if games_eff.len() else 0.0
    all_roles = picks.group_by("champion").agg(pl.col("n_eff").sum().alias("picks_all_eff"))
    return (
        picks.join(bans.select("champion", "bans", "bans_eff"), on="champion", how="left")
        .join(all_roles, on="champion")
        .with_columns(pl.col("bans", "bans_eff").fill_null(0))
        .with_columns(
            wr=pl.col("wins") / pl.col("n"),
            wr_shrunk=shrunk_rate(pl.col("wins"), pl.col("n"), pl.lit(0.5)),
            pick_rate=pl.col("n_eff") / games_eff,
            ban_rate=pl.col("bans_eff") / games_eff,
            presence=(pl.col("picks_all_eff") + pl.col("bans_eff")) / games_eff,
            low_data=low_data(pl.col("n")),
        )
        .drop("picks_all_eff")
        .sort(*BASELINE_KEYS)
    )


# -- matchups ------------------------------------------------------------------------------


def _first_bloods(s: Silver) -> pl.DataFrame:
    return (
        s.kills.sort("clock_s")
        .group_by("game_id")
        .first()
        .select(
            "game_id",
            pl.col("killer_id").alias("fb_killer"),
            pl.col("victim_id").alias("fb_victim"),
        )
    )


def matchups_suff(s: Silver) -> pl.DataFrame:
    """Per role x champion x enemy champion: games, wins, gold/xp diff sums, lane kills."""
    pairs = lane_pairs(s)
    for t, cols in ((600, ("total_gold",)), (900, ("total_gold", "xp"))):
        mine = frame_at(s, t, cols).rename({c: f"{c}_{t}" for c in cols})
        theirs = mine.rename({"player_id": "enemy_id", **{f"{c}_{t}": f"e_{c}_{t}" for c in cols}})
        pairs = pairs.join(mine, on=["game_id", "player_id"], how="left").join(
            theirs, on=["game_id", "enemy_id"], how="left"
        )
    early = s.kills.filter(pl.col("clock_s") < LANE_WINDOW_S)
    lane_k = early.group_by(
        "game_id", pl.col("killer_id").alias("player_id"), pl.col("victim_id").alias("enemy_id")
    ).len("lane_kills")
    lane_d = lane_k.rename(
        {"player_id": "enemy_id", "enemy_id": "player_id", "lane_kills": "lane_deaths"}
    )
    fb = _first_bloods(s)
    pairs = (
        pairs.join(lane_k, on=["game_id", "player_id", "enemy_id"], how="left")
        .join(lane_d, on=["game_id", "player_id", "enemy_id"], how="left")
        .join(fb, on="game_id", how="left")
        .with_columns(
            gd10=pl.col("total_gold_600") - pl.col("e_total_gold_600"),
            gd15=pl.col("total_gold_900") - pl.col("e_total_gold_900"),
            xpd15=pl.col("xp_900") - pl.col("e_xp_900"),
            fb_for=(pl.col("fb_killer") == pl.col("player_id"))
            & (pl.col("fb_victim") == pl.col("enemy_id")),
            fb_against=(pl.col("fb_killer") == pl.col("enemy_id"))
            & (pl.col("fb_victim") == pl.col("player_id")),
        )
    )
    sums = []
    for col in ("gd10", "gd15", "xpd15"):
        sums += [
            pl.col(col).is_not_null().sum().alias(f"n_{col}"),
            pl.col(col).sum().alias(f"{col}_sum"),
            (pl.col(col) ** 2).sum().alias(f"{col}_sq"),
        ]
    return pairs.group_by("patch", *MATCHUP_KEYS).agg(
        pl.len().alias("n"),
        pl.col("won").sum().alias("wins"),
        *sums,
        pl.col("lane_kills").fill_null(0).sum(),
        pl.col("lane_deaths").fill_null(0).sum(),
        pl.col("fb_for").fill_null(False).sum(),
        pl.col("fb_against").fill_null(False).sum(),
    )


def matchups_final(
    suff: pl.DataFrame, baseline: pl.DataFrame, weights: pl.DataFrame
) -> pl.DataFrame:
    """WR raw/shrunk toward my champion's role WR, 80% interval, lane diffs and rates, n.

    Everything shown is from raw counts (module docstring); `n_eff` is kept for reference.
    """
    m = weighted(suff, weights, MATCHUP_KEYS)
    prior = baseline.select("champion", "role", pl.col("wr_shrunk").alias("prior"))
    lo, hi = ci80(pl.col("wins"), pl.col("n"), pl.col("prior"))
    means = [(pl.col(f"{c}_sum") / pl.col(f"n_{c}")).alias(c) for c in ("gd10", "gd15", "xpd15")]
    return (
        m.join(prior, on=["champion", "role"], how="left")
        .with_columns(pl.col("prior").fill_null(0.5))
        .with_columns(*means)
        .with_columns(
            wr_raw=pl.col("wins") / pl.col("n"),
            wr_shrunk=shrunk_rate(pl.col("wins"), pl.col("n"), pl.col("prior")),
            ci80_low=lo,
            ci80_high=hi,
            lane_kill_rate=pl.col("lane_kills") / pl.col("n"),
            lane_death_rate=pl.col("lane_deaths") / pl.col("n"),
            fb_for_rate=pl.col("fb_for") / pl.col("n"),
            fb_against_rate=pl.col("fb_against") / pl.col("n"),
            low_data=low_data(pl.col("n")),
        )
        .select(
            *MATCHUP_KEYS,
            "n",
            "n_eff",
            "wins",
            "wr_raw",
            "prior",
            "wr_shrunk",
            "ci80_low",
            "ci80_high",
            "gd10",
            "gd15",
            "xpd15",
            "lane_kill_rate",
            "lane_death_rate",
            "fb_for_rate",
            "fb_against_rate",
            "low_data",
        )
        .sort(*MATCHUP_KEYS)
    )


# -- item_lift -----------------------------------------------------------------------------


def item_lift_suff(s: Silver) -> pl.DataFrame:
    """Per role x champion x enemy x completed item: games built and wins when built."""
    built = completed_buys(s).select("game_id", "player_id", "item").unique()
    pairs = lane_pairs(s).select("game_id", "player_id", "patch", *MATCHUP_KEYS, "won")
    return (
        pairs.join(built, on=["game_id", "player_id"])
        .group_by("patch", *MATCHUP_KEYS, "item")
        .agg(pl.len().alias("n"), pl.col("won").sum().alias("wins"))
    )


def item_lift_final(
    suff: pl.DataFrame, matchups: pl.DataFrame, weights: pl.DataFrame
) -> pl.DataFrame:
    """Smoothed WR when the item is built vs this enemy (raw counts), divided by the matchup WR.

    Below the minimum support (n < 8) `lift` is null and `below_support` is true.
    """
    w = weighted(suff, weights, [*MATCHUP_KEYS, "item"])
    base = matchups.select(*MATCHUP_KEYS, pl.col("wr_shrunk").alias("base"))
    supported = pl.col("n") >= ITEM_LIFT_MIN_SUPPORT
    return (
        w.join(base, on=MATCHUP_KEYS, how="inner")
        .with_columns(wr_with=shrunk_rate(pl.col("wins"), pl.col("n"), pl.col("base")))
        .with_columns(
            lift=pl.when(supported).then(pl.col("wr_with") / pl.col("base")),
            below_support=~supported,
            low_data=low_data(pl.col("n")),
        )
        .select(
            *MATCHUP_KEYS,
            "item",
            "n",
            "n_eff",
            "wr_with",
            "base",
            "lift",
            "below_support",
            "low_data",
        )
        .sort(*MATCHUP_KEYS, "item")
    )


# -- lane_depth_risk -----------------------------------------------------------------------


def lane_depth_suff(s: Silver) -> pl.DataFrame:
    """Histogram of lane depth for deaths and kills in the player's own lane, by phase."""
    k = zone_of_kill(s)
    out = []
    for kind, who in (("death", "victim"), ("kill", "killer")):
        lane = pl.col(f"{who}_role").replace_strict(ROLE_LANE, default=None)
        rows = k.filter(pl.col("zone") == lane).with_columns(
            depth=lane_depth(pl.col("x"), pl.col("y"), pl.col(f"{who}_side")),
            phase=phase_of(pl.col("clock_s")),
        )
        out.append(
            rows.group_by(
                "patch",
                pl.col(f"{who}_champion").alias("champion"),
                pl.col(f"{who}_role").alias("role"),
                "phase",
                pl.lit(kind).alias("kind"),
                to_bin(pl.col("depth"), DEPTH_BIN).alias("bin"),
            ).len("n")
        )
    return pl.concat(out)


def lane_depth_final(suff: pl.DataFrame, weights: pl.DataFrame) -> pl.DataFrame:
    """Safe line = depth past which 60% of deaths happen (the 40th percentile of death depth)."""
    keys = ["champion", "role", "phase", "kind"]
    w = weighted(suff, weights, [*keys, "bin"])
    q = 1 - SAFE_LINE_DEATH_SHARE
    deaths = hist_quantiles(w.filter(pl.col("kind") == "death"), keys, DEPTH_BIN, (q, 0.5))
    deaths = deaths.rename({f"p{round(q * 100)}": "safe_line", "p50": "death_depth_p50"})
    kills = hist_quantiles(w.filter(pl.col("kind") == "kill"), keys, DEPTH_BIN, (0.5,))
    kills = kills.select(
        "champion",
        "role",
        "phase",
        pl.col("n").alias("n_kills"),
        pl.col("p50").alias("kill_depth_p50"),
    )
    return (
        deaths.drop("kind")
        .rename({"n": "n_deaths", "n_eff": "n_eff_deaths"})
        .join(kills, on=["champion", "role", "phase"], how="full", coalesce=True)
        .with_columns(low_data=low_data(pl.col("n_deaths").fill_null(0)))
        .sort("champion", "role", "phase")
    )
