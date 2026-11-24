"""Curve tables: gold_curves, level_curves, item_timing, build_paths, inventory_by_minute,
power_spikes (P4). Pure; `_suff` = mergeable statistics, `_final` = derived on read."""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import hist_quantiles, low_data, to_bin, weighted
from stratejaiz.stats.inputs import Silver, completed_buys, lane_pairs, players

GOLD_BIN = 100
CLOCK_BIN = 30
TIMELINE_END_S = 2100  # 35:00, the scrub timeline's last frame (docs/06-scrub-timeline.md)
INVENTORY_CLASSES = ("completed", "boots", "starter", "support")
BASIC_BOOTS_MAX_COST = 300
LEVEL_6_UPS = 5  # level 6 = the 5th level-up from level 1
CR = ["champion", "role"]


def _player_frames(s: Silver) -> pl.DataFrame:
    p = players(s).select("game_id", "player_id", "patch", "champion", "role")
    return s.frames.filter(pl.col("t") <= TIMELINE_END_S).join(p, on=["game_id", "player_id"])


# -- gold_curves / level_curves ------------------------------------------------------------


def gold_curves_suff(s: Silver) -> pl.DataFrame:
    """Histogram of total gold per champion x role x 30 s (role-level curves sum over champions)."""
    f = _player_frames(s)
    return f.group_by("patch", *CR, "t", to_bin(pl.col("total_gold"), GOLD_BIN).alias("bin")).len(
        "n"
    )


def gold_curves_final(suff: pl.DataFrame, weights: pl.DataFrame, by_champion: bool) -> pl.DataFrame:
    """p25/p50/p75 total gold per (champion x) role x 30 s, plus p50 gold per minute."""
    keys = [*CR, "t"] if by_champion else ["role", "t"]
    w = weighted(suff, weights, [*keys, "bin"])
    q = hist_quantiles(w, keys, GOLD_BIN)
    group = keys[:-1]
    return (
        q.sort(*keys)
        .with_columns(gold_per_min=(pl.col("p50") - pl.col("p50").shift(2).over(group)))
        .with_columns(low_data=low_data(pl.col("n")))
    )


def level_curves_suff(s: Silver) -> pl.DataFrame:
    """Histogram of champion level per champion x role x 30 s."""
    f = _player_frames(s)
    return f.group_by("patch", *CR, "t", pl.col("level").alias("bin")).len("n")


def level_curves_final(suff: pl.DataFrame, weights: pl.DataFrame) -> pl.DataFrame:
    """p25/p50/p75 level per champion x role x 30 s (whole levels, no interpolation)."""
    w = weighted(suff, weights, [*CR, "t", "bin"])
    q = hist_quantiles(w, [*CR, "t"], 1.0, discrete=True)
    return q.with_columns(low_data=low_data(pl.col("n"))).sort(*CR, "t")


# -- item_timing / build_paths -------------------------------------------------------------


def games_per_champ_role(s: Silver) -> pl.DataFrame:
    """Games per champion x role x patch (denominator for shares)."""
    return (
        players(s)
        .group_by("patch", *CR)
        .agg(pl.len().alias("n"), pl.col("won").sum().alias("wins"))
    )


def item_timing_suff(s: Silver) -> pl.DataFrame:
    """Histogram of the first purchase clock of each completed item per champion x role."""
    b = completed_buys(s)
    return b.group_by("patch", *CR, "item", to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")).len(
        "n"
    )


def item_timing_final(
    suff: pl.DataFrame, games: pl.DataFrame, weights: pl.DataFrame
) -> pl.DataFrame:
    """Purchase clock p25/p50/p75 and the share of games the item was built."""
    w = weighted(suff, weights, [*CR, "item", "bin"])
    q = hist_quantiles(w, [*CR, "item"], CLOCK_BIN)
    g = weighted(games, weights, CR).select(
        *CR, pl.col("n").alias("games"), pl.col("n_eff").alias("games_eff")
    )
    return (
        q.join(g, on=CR)
        .with_columns(share=pl.col("n_eff") / pl.col("games_eff"), low_data=low_data(pl.col("n")))
        .sort(*CR, "p50")
    )


def build_paths_suff(s: Silver) -> pl.DataFrame:
    """First three completed items in order per player-game, as a path string."""
    b = completed_buys(s).filter(pl.col("order") <= 3).sort("order")
    paths = b.group_by("game_id", "player_id", "patch", *CR, "won").agg(
        pl.col("item").str.join(" > ").alias("path")
    )
    return paths.group_by("patch", *CR, "path").agg(
        pl.len().alias("n"), pl.col("won").sum().alias("wins")
    )


def build_paths_final(
    suff: pl.DataFrame, games: pl.DataFrame, weights: pl.DataFrame, top: int = 3
) -> pl.DataFrame:
    """Top paths per champion x role with frequency (share of games) and WR."""
    w = weighted(suff, weights, [*CR, "path"])
    g = weighted(games, weights, CR).select(*CR, pl.col("n_eff").alias("games_eff"))
    return (
        w.join(g, on=CR)
        .with_columns(
            freq=pl.col("n_eff") / pl.col("games_eff"),
            wr=pl.col("wins") / pl.col("n"),
            low_data=low_data(pl.col("n")),
        )
        .sort("n_eff", descending=True)
        .group_by(CR, maintain_order=True)
        .head(top)
        .with_columns(rank=pl.int_range(1, pl.len() + 1).over(CR))
        .select(*CR, "rank", "path", "n", "n_eff", "freq", "wr", "low_data")
        .sort(*CR, "rank")
    )


# -- inventory_by_minute -------------------------------------------------------------------


def _ownership(s: Silver) -> pl.DataFrame:
    """Completed items and boots owned per player at each 30 s tick (bought, not yet sold)."""
    # Basic Boots are consumed by their upgrade (no sell event), so they are left out.
    buys = (
        completed_buys(s, INVENTORY_CLASSES)
        .filter(~((pl.col("class") == "boots") & (pl.col("cost") <= BASIC_BOOTS_MAX_COST)))
        .select("game_id", "player_id", "item", "clock_s")
    )
    sells = (
        s.purchases.filter(pl.col("kind") == "sell")
        .group_by("game_id", "player_id", "item")
        .agg(pl.col("clock_s").min().alias("sold_s"))
    )
    ticks = pl.DataFrame(
        {"t": list(range(0, TIMELINE_END_S + 1, CLOCK_BIN))}, schema={"t": pl.Int64}
    )
    owned = (
        buys.join(sells, on=["game_id", "player_id", "item"], how="left")
        .join(ticks, how="cross")
        .filter(pl.col("clock_s") <= pl.col("t"))
        .filter(pl.col("sold_s").is_null() | (pl.col("sold_s") > pl.col("t")))
    )
    return owned.select("game_id", "player_id", "item", "t")


def inventory_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Item ownership counts and alive-game counts per champion x role (x enemy) x 30 s.

    Ownership counts only games still running at t, the same games as the denominator, so a
    share can never exceed 1 (finished games keep their last inventory otherwise).
    """
    pairs = lane_pairs(s).select("game_id", "player_id", "patch", *CR, "enemy", "duration_s")
    owned = (
        _ownership(s)
        .join(pairs, on=["game_id", "player_id"])
        .filter(pl.col("duration_s") >= pl.col("t"))
    )
    ticks = pl.DataFrame(
        {"t": list(range(0, TIMELINE_END_S + 1, CLOCK_BIN))}, schema={"t": pl.Int64}
    )
    alive = pairs.join(ticks, how="cross").filter(pl.col("duration_s") >= pl.col("t"))
    counts = owned.group_by("game_id", "player_id", "t").len("items")
    sizes = alive.join(counts, on=["game_id", "player_id", "t"], how="left").with_columns(
        pl.col("items").fill_null(0)
    )
    return {
        "inventory_items": owned.group_by("patch", *CR, "enemy", "t", "item").len("n"),
        "inventory_games": alive.group_by("patch", *CR, "enemy", "t").len("n"),
        "inventory_sizes": sizes.group_by(
            "patch", *CR, "enemy", "t", pl.col("items").alias("bin")
        ).len("n"),
    }


def inventory_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, by_enemy: bool
) -> pl.DataFrame:
    """Share of games each item is owned at t, and the median number of items owned.

    `by_enemy` keeps the enemy laner in the grain (used when that matchup has n >= 10).
    """
    keys = [*CR, "enemy", "t"] if by_enemy else [*CR, "t"]
    items = weighted(suff["inventory_items"], weights, [*keys, "item"])
    games = weighted(suff["inventory_games"], weights, keys).select(
        *keys, pl.col("n").alias("games"), pl.col("n_eff").alias("games_eff")
    )
    sizes = hist_quantiles(
        weighted(suff["inventory_sizes"], weights, [*keys, "bin"]), keys, 1.0, (0.5,), discrete=True
    )
    out = (
        items.join(games, on=keys)
        .join(sizes.select(*keys, pl.col("p50").alias("items_owned_p50")), on=keys, how="left")
        .with_columns(
            share=pl.col("n_eff") / pl.col("games_eff"), low_data=low_data(pl.col("games"))
        )
    )
    return out.select(
        *keys, "item", "share", "n", "games", "games_eff", "items_owned_p50", "low_data"
    ).sort(*keys, "share", descending=[False] * len(keys) + [True])


# -- power_spikes --------------------------------------------------------------------------


def power_spikes_suff(s: Silver) -> pl.DataFrame:
    """Histograms of the level-6 clock and the first and second completed-item clocks.

    Level 6 is the clock of the player's 5th level-up event (level 1 + 5), not the next 30 s
    frame, which read about 15 s late on average.
    """
    p = players(s).select("game_id", "player_id", "patch", *CR)
    lvl6 = (
        s.level_ups.sort("clock_s")
        .with_columns(k=pl.int_range(1, pl.len() + 1).over("game_id", "player_id"))
        .filter(pl.col("k") == LEVEL_6_UPS)
        .join(p, on=["game_id", "player_id"])
        .with_columns(spike=pl.lit("level_6"))
    )
    b = (
        completed_buys(s)
        .filter(pl.col("order") <= 2)
        .with_columns(spike=pl.format("item_{}", pl.col("order")))
        .select("game_id", "player_id", "patch", *CR, "clock_s", "spike")
    )
    both = pl.concat([lvl6.select(b.columns), b])
    return both.group_by(
        "patch", *CR, "spike", to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")
    ).len("n")


def power_spikes_final(suff: pl.DataFrame, weights: pl.DataFrame) -> pl.DataFrame:
    """Clock p25/p50/p75 per spike. `wp_bump` is filled from M1 residuals in P5."""
    w = weighted(suff, weights, [*CR, "spike", "bin"])
    q = hist_quantiles(w, [*CR, "spike"], CLOCK_BIN)
    return q.with_columns(
        wp_bump=pl.lit(None, dtype=pl.Float64), low_data=low_data(pl.col("n"))
    ).sort(*CR, "spike")
