"""Meta tables for the API (P7): team names and current rosters. Pure.

The hosted demo holds gold tables and models only (D-42), so names and rosters the UI needs
are derived here as small aggregate tables instead of being read from silver at request time.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import patch_ordinal
from stratejaiz.stats.inputs import Silver, players

ROSTER_LOOKBACK_GAMES = 10


def teams_table(s: Silver) -> pl.DataFrame:
    """One row per team: name (latest seen), games, wins, newest patch played."""
    g = s.games.filter(pl.col("patch").is_not_null())
    sides = pl.concat(
        [
            g.select(
                pl.col("blue_team_id").alias("team_id"),
                pl.col("blue_team").alias("name"),
                "patch",
                "start",
                (pl.col("winner_team_id") == pl.col("blue_team_id")).alias("won"),
            ),
            g.select(
                pl.col("red_team_id").alias("team_id"),
                pl.col("red_team").alias("name"),
                "patch",
                "start",
                (pl.col("winner_team_id") == pl.col("red_team_id")).alias("won"),
            ),
        ]
    )
    return (
        sides.sort("start")
        .group_by("team_id")
        .agg(
            pl.col("name").last(),
            pl.len().alias("games"),
            pl.col("won").sum().alias("wins"),
            pl.col("patch").sort_by(patch_ordinal(pl.col("patch"))).last().alias("latest_patch"),
            pl.col("start").max().alias("last_game"),
        )
        .sort("name")
    )


def rosters_table(s: Silver) -> pl.DataFrame:
    """Each team's most frequent player per role over its last 10 games (the default lineup)."""
    p = players(s).join(s.games.select("game_id", "start"), on="game_id")
    recent = p.with_columns(
        rank=pl.col("start").rank("dense", descending=True).over("team_id")
    ).filter(pl.col("rank") <= ROSTER_LOOKBACK_GAMES)
    return (
        recent.group_by("team_id", "role", "player_id", "player_name")
        .agg(pl.len().alias("games"))
        .sort("games", descending=True)
        .group_by("team_id", "role", maintain_order=True)
        .first()
        .sort("team_id", "role")
    )
