"""Gold table `champion_synergy`: how a champion did with each teammate champion (Build Lab).

A pair is two champions on the same team in the same game; each game counts once per ordered
pair, so (Rumble top, Vi jungle) and (Vi jungle, Rumble top) are separate rows. The win rate is
shrunk toward the champion's own raw win rate in that role, with prior strength K:
(wins + K * prior) / (n + K). Shrinkage uses raw counts, not the patch-weighted sums, so the
shown games and wins reconcile with the shown rate (weighted sums let a 7-of-16 pair rank as a
best partner). `n_eff` / `wins_eff` are still stored, like every gold table. The gold table uses
the default K; the API re-shrinks from `wins`, `n` and `prior` with the Settings K. Pure Polars.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import K_PRIOR, low_data, shrunk_rate, weighted
from stratejaiz.stats.inputs import Silver, players

KEYS = ["champion", "role", "partner", "partner_role"]


def champion_synergy_suff(s: Silver) -> pl.DataFrame:
    """Games and wins per ordered teammate pair (champion x role x partner x partner role)."""
    p = players(s).select("game_id", "team_id", "player_id", "patch", "champion", "role", "won")
    mates = p.select(
        "game_id",
        "team_id",
        pl.col("player_id").alias("partner_id"),
        pl.col("champion").alias("partner"),
        pl.col("role").alias("partner_role"),
    )
    return (
        p.join(mates, on=["game_id", "team_id"])
        .filter(pl.col("player_id") != pl.col("partner_id"))
        .group_by("patch", *KEYS)
        .agg(pl.len().alias("n"), pl.col("won").sum().alias("wins"))
    )


def champion_synergy_final(
    suff: pl.DataFrame, baseline: pl.DataFrame, weights: pl.DataFrame, k: float = K_PRIOR
) -> pl.DataFrame:
    """Raw and shrunk win rate per pair; the prior is the champion's own win rate in its role."""
    w = weighted(suff, weights, KEYS)
    prior = baseline.select("champion", "role", (pl.col("wins") / pl.col("n")).alias("prior"))
    return (
        w.join(prior, on=["champion", "role"], how="left")
        .with_columns(pl.col("prior").fill_null(0.5))
        .with_columns(
            win_rate=pl.col("wins") / pl.col("n"),
            wr_shrunk=shrunk_rate(pl.col("wins"), pl.col("n"), pl.col("prior"), k),
            low_data=low_data(pl.col("n")),
        )
        .select(
            *KEYS,
            "n",
            "wins",
            "n_eff",
            "wins_eff",
            "prior",
            "win_rate",
            "wr_shrunk",
            "low_data",
        )
        .sort(*KEYS)
    )
