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


GD15_T = 900  # gold difference is read at 15:00 (frames are every 30 s)


def _team_games(games: pl.DataFrame) -> pl.DataFrame:
    """One row per team per game: team, opponent, side, win, patch and length."""
    base = games.select(
        "game_id", "patch", "duration_s", "winner_team_id", "blue_team_id", "red_team_id"
    )
    blue = base.select(
        "game_id",
        "patch",
        "duration_s",
        "winner_team_id",
        pl.col("blue_team_id").alias("team_id"),
        pl.col("red_team_id").alias("opp_id"),
        pl.lit("blue").alias("side"),
    )
    red = base.select(
        "game_id",
        "patch",
        "duration_s",
        "winner_team_id",
        pl.col("red_team_id").alias("team_id"),
        pl.col("blue_team_id").alias("opp_id"),
        pl.lit("red").alias("side"),
    )
    return pl.concat([blue, red]).with_columns(won=pl.col("team_id") == pl.col("winner_team_id"))


def org_matchups_table(
    games: pl.DataFrame,
    participants: pl.DataFrame,
    team_frames: pl.DataFrame,
    objectives: pl.DataFrame,
) -> pl.DataFrame:
    """Per team, patch, opponent and side: games, wins, length, gold diff at 15, first dragon and
    first Baron counts, kills and deaths (D-103). Sums, so any filter can be re-aggregated."""
    tg = _team_games(games)
    gold = team_frames.filter(pl.col("t") == GD15_T).select("game_id", "team_id", "gold")
    gd15 = (
        tg.select("game_id", "team_id", "opp_id")
        .join(gold, on=["game_id", "team_id"])
        .join(gold.rename({"team_id": "opp_id", "gold": "opp_gold"}), on=["game_id", "opp_id"])
        .select("game_id", "team_id", (pl.col("gold") - pl.col("opp_gold")).alias("gd15"))
    )
    firsts = []
    for name in ("dragon", "baron"):
        first = (
            objectives.filter(pl.col("objective") == name, pl.col("team_id").is_not_null())
            .sort("clock_s")
            .group_by("game_id")
            .agg(pl.col("team_id").first().alias(f"first_{name}_team"))
        )
        firsts.append(first)
    kd = participants.group_by("game_id", "team_id").agg(
        pl.col("kills").sum().alias("kills"), pl.col("deaths").sum().alias("deaths")
    )
    rows = (
        tg.join(gd15, on=["game_id", "team_id"], how="left")
        .join(firsts[0], on="game_id", how="left")
        .join(firsts[1], on="game_id", how="left")
        .join(kd, on=["game_id", "team_id"], how="left")
    )
    return (
        rows.group_by("team_id", "patch", "opp_id", "side")
        .agg(
            pl.len().cast(pl.Int64).alias("games"),
            pl.col("won").cast(pl.Int64).sum().alias("wins"),
            pl.col("duration_s").sum().cast(pl.Float64).alias("duration_s_sum"),
            pl.col("gd15").sum().cast(pl.Float64).alias("gd15_sum"),
            pl.col("gd15").is_not_null().cast(pl.Int64).sum().alias("gd15_n"),
            (pl.col("first_dragon_team") == pl.col("team_id"))
            .cast(pl.Int64)
            .sum()
            .alias("first_dragon"),
            (pl.col("first_baron_team") == pl.col("team_id"))
            .cast(pl.Int64)
            .sum()
            .alias("first_baron"),
            pl.col("kills").sum().cast(pl.Int64).alias("kills_sum"),
            pl.col("deaths").sum().cast(pl.Int64).alias("deaths_sum"),
        )
        .sort("team_id", "patch", "opp_id", "side")
    )


def org_rosters_table(games: pl.DataFrame, participants: pl.DataFrame) -> pl.DataFrame:
    """Games per team, patch, role and player: the roster each org fielded per patch (D-103)."""
    return (
        participants.join(games.select("game_id", "patch"), on="game_id")
        .group_by("team_id", "patch", "role", "player_id", "player_name")
        .agg(pl.len().cast(pl.Int64).alias("games"))
        .sort("team_id", "patch", "role", "games", descending=[False, False, False, True])
    )


def h2h_champions_table(games: pl.DataFrame, participants: pl.DataFrame) -> pl.DataFrame:
    """Per team, opponent, patch and champion: the team's picks and wins in that matchup (D-103)."""
    tg = _team_games(games).select("game_id", "team_id", "opp_id", "patch")
    return (
        participants.join(tg, on=["game_id", "team_id"])
        .group_by("team_id", "opp_id", "patch", "champion")
        .agg(
            pl.len().cast(pl.Int64).alias("picks"), pl.col("won").cast(pl.Int64).sum().alias("wins")
        )
        .sort("team_id", "opp_id", "patch", "champion")
    )


def team_role_champions_table(games: pl.DataFrame, participants: pl.DataFrame) -> pl.DataFrame:
    """Per team, patch, role and champion: picks and wins (Draft playbook usual picks, D-104)."""
    return (
        participants.join(games.select("game_id", "patch"), on="game_id")
        .group_by("team_id", "patch", "role", "champion")
        .agg(
            pl.len().cast(pl.Int64).alias("picks"), pl.col("won").cast(pl.Int64).sum().alias("wins")
        )
        .sort("team_id", "patch", "role", "champion")
    )
