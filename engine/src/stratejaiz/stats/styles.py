"""Team styles (D-139): how a team's games go when they start fast or slow. Pure.

Each team game is classed by its early tempo: "fast" when the team had more kills by 10:00 than
the league median of team kills at 10:00 (the cut is stored in every row), else "slow". Per team
and style: games, wins, average gold lead at 15:00 (own minus enemy), the share of games they took
the first dragon, Herald, void grub and tower, and the average game length. All patches, raw
counts; under 10 games is flagged low data. It describes how games began, not intent.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import low_data
from stratejaiz.stats.inputs import Silver
from stratejaiz.stats.objectives import _firsts

TEMPO_T = 600  # kills counted up to 10:00
GOLD_T = 900  # gold lead at 15:00
FIRSTS = {
    "dragon": "first_dragon",
    "herald": "first_herald",
    "void_grub": "first_grub",
    "tower": "first_tower",
}


def classify(kills10: pl.Expr, cut: float) -> pl.Expr:
    """'fast' when kills by 10:00 are above the league median `cut`, else 'slow'."""
    return pl.when(kills10 > cut).then(pl.lit("fast")).otherwise(pl.lit("slow"))


def team_styles(s: Silver) -> pl.DataFrame:
    """One row per team and style (see module doc)."""
    tf = s.team_frames
    at10 = tf.filter(pl.col("t") == TEMPO_T).select(
        "game_id", "team_id", pl.col("kills").alias("k10")
    )
    at15 = tf.filter(pl.col("t") == GOLD_T).select(
        "game_id", "team_id", pl.col("gold").alias("g15")
    )
    enemy15 = at15.rename({"team_id": "enemy_id", "g15": "e15"})
    games = s.games.filter(pl.col("patch").is_not_null()).select(
        "game_id", "duration_s", "winner_team_id"
    )
    tg = (
        at10.join(games, on="game_id")
        .join(at15, on=["game_id", "team_id"], how="left")
        .join(enemy15, on="game_id", how="left")
        .filter(pl.col("enemy_id").is_null() | (pl.col("enemy_id") != pl.col("team_id")))
        .unique(["game_id", "team_id"])
    )
    cut = float(tg["k10"].median() or 0)
    firsts = _firsts(s).filter(pl.col("objective").is_in(list(FIRSTS)))
    for obj, col in FIRSTS.items():
        took = firsts.filter(pl.col("objective") == obj).select(
            "game_id", pl.col("team_id"), pl.lit(1).alias(col)
        )
        tg = tg.join(took, on=["game_id", "team_id"], how="left").with_columns(
            pl.col(col).fill_null(0)
        )
    return (
        tg.with_columns(
            style=classify(pl.col("k10"), cut),
            won=(pl.col("winner_team_id") == pl.col("team_id")).cast(pl.Int64),
            gd15=pl.col("g15") - pl.col("e15"),
        )
        .group_by("team_id", "style")
        .agg(
            pl.len().alias("games"),
            pl.col("won").sum().alias("wins"),
            pl.col("gd15").mean().alias("gd15"),
            pl.col("gd15").is_not_null().sum().alias("gd15_n"),
            *[pl.col(c).mean().alias(c) for c in FIRSTS.values()],
            pl.col("duration_s").mean().alias("avg_duration_s"),
            pl.col("k10").mean().alias("kills10"),
        )
        .with_columns(kills10_cut=pl.lit(cut), low_data=low_data(pl.col("games")))
        .sort("team_id", "style")
    )
