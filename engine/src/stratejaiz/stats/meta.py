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


ROLE_COLUMNS = ("top", "jungle", "mid", "bot", "support")


def champion_stats_table(
    games: pl.DataFrame, participants: pl.DataFrame, draft_actions: pl.DataFrame
) -> pl.DataFrame:
    """Picks, wins and bans per champion and patch, plus picks per role (Champions screen).

    Raw counts, not weighted: the screen shows "what pros did and how often", so a pick is one
    game. Bans come from the draft actions; a champion banned but never picked has 0 picks.
    """
    patch = games.select("game_id", "patch")
    picks = (
        participants.join(patch, on="game_id")
        .group_by("patch", "champion")
        .agg(
            pl.len().alias("picks"),
            pl.col("won").cast(pl.Int64).sum().alias("wins"),
            *[(pl.col("role") == r).cast(pl.Int64).sum().alias(f"picks_{r}") for r in ROLE_COLUMNS],
        )
    )
    bans = (
        draft_actions.filter(pl.col("action") == "ban", pl.col("champion").is_not_null())
        .join(patch, on="game_id")
        .group_by("patch", "champion")
        .agg(pl.len().alias("bans"))
    )
    counts = ["picks", "wins", "bans", *[f"picks_{r}" for r in ROLE_COLUMNS]]
    return (
        picks.join(bans, on=["patch", "champion"], how="full", coalesce=True)
        .with_columns(pl.col(c).fill_null(0).cast(pl.Int64) for c in counts)
        .sort("patch", "champion")
    )


def patch_games_table(games: pl.DataFrame) -> pl.DataFrame:
    """Games per patch: the denominator for pick, ban and presence rates."""
    return games.group_by("patch").agg(pl.len().cast(pl.Int64).alias("games")).sort("patch")


def team_champion_stats_table(
    games: pl.DataFrame, participants: pl.DataFrame, draft_actions: pl.DataFrame
) -> pl.DataFrame:
    """Per patch, team and champion: the team's picks and wins on it, its own bans of it, and bans
    of it by the team's opponents (D-101). Raw counts: one pick is one pro game."""
    patch = games.select("game_id", "patch")
    picks = (
        participants.join(patch, on="game_id")
        .group_by("patch", "team_id", "champion")
        .agg(pl.len().alias("picks"), pl.col("won").cast(pl.Int64).sum().alias("wins"))
    )
    bans = draft_actions.filter(pl.col("action") == "ban", pl.col("champion").is_not_null()).join(
        patch, on="game_id"
    )
    by_team = bans.group_by("patch", "team_id", "champion").agg(pl.len().alias("bans_by_team"))
    team_games = participants.select("game_id", "team_id").unique()
    against = (
        team_games.join(bans.rename({"team_id": "banned_by"}), on="game_id")
        .filter(pl.col("banned_by") != pl.col("team_id"))
        .group_by("patch", "team_id", "champion")
        .agg(pl.len().alias("bans_against"))
    )
    keys = ["patch", "team_id", "champion"]
    counts = ["picks", "wins", "bans_by_team", "bans_against"]
    return (
        picks.join(by_team, on=keys, how="full", coalesce=True)
        .join(against, on=keys, how="full", coalesce=True)
        .with_columns(pl.col(c).fill_null(0).cast(pl.Int64) for c in counts)
        .sort(keys)
    )
