"""How one team's draft changes from game 1 to game 5 of a Fearless series (D-160). Pure.

Every series in the data is hard Fearless (no champion repeats), so champion pools shrink with each
game. Counts are raw games over all patches from the gold table `draft_priority`, so every rate
matches the n beside it. Associations: what the team did and how often, never why.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context

LOW_DATA_N = 10
GAMES = (1, 2, 3, 4, 5)
LATE_FROM = 3  # games 3 to 5 are "late", games 1 and 2 "early"
TOP_PICKS = 4
TOP_BANS = 3
TOP_CHANGES = 4
MAIN_POOL = 10  # a team's ten most-picked champions
MIN_REPEAT = 2  # one game is not a habit


def _counts(ctx: Context) -> pl.DataFrame:
    """Raw count per team, game number, action and champion (all phases summed)."""
    return (
        ctx.table("draft_priority")
        .filter(pl.col("game_number") != "*")
        .with_columns(pl.col("game_number").cast(pl.Int64))
        .group_by("team_id", "game_number", "action", "champion")
        .agg(pl.col("n").sum().cast(pl.Int64), pl.col("team_games").first().cast(pl.Int64))
    )


def _main_pool_share(counts: pl.DataFrame) -> pl.DataFrame:
    """Per team and game number: picks that come from the team's ten most-picked champions."""
    picks = counts.filter(pl.col("action") == "pick")
    main = (
        picks.group_by("team_id", "champion")
        .agg(pl.col("n").sum())
        .sort("team_id", "n", "champion", descending=[False, True, False])
        .group_by("team_id", maintain_order=True)
        .head(MAIN_POOL)
        .select("team_id", "champion", main=pl.lit(True))
    )
    return (
        picks.join(main, on=["team_id", "champion"], how="left")
        .group_by("team_id", "game_number")
        .agg(
            pl.col("n").sum().alias("picks"),
            pl.col("n").filter(pl.col("main").is_not_null()).sum().alias("main_picks"),
        )
    )


def _top(rows: pl.DataFrame, action: str, k: int) -> list[dict[str, Any]]:
    top = rows.filter(pl.col("action") == action).sort("n", "champion", descending=[True, False])
    return [
        {
            "champion": r["champion"],
            "n": r["n"],
            "games": r["team_games"],
            "share": round(r["n"] / r["team_games"], 4),
        }
        for r in top.head(k).to_dicts()
    ]


def _changes(mine: pl.DataFrame, early_games: int, late_games: int) -> list[dict[str, Any]]:
    """Pick rate per champion in games 3 to 5 against games 1 and 2, biggest rise first."""
    late = pl.col("game_number") >= LATE_FROM
    by_champ = (
        mine.filter(pl.col("action") == "pick")
        .group_by("champion")
        .agg(
            pl.col("n").filter(~late).sum().alias("early_n"),
            pl.col("n").filter(late).sum().alias("late_n"),
        )
        .with_columns(
            delta=pl.col("late_n") / max(late_games, 1) - pl.col("early_n") / max(early_games, 1)
        )
        .sort("delta", "champion", descending=[True, False])
    )
    return [
        {
            "champion": r["champion"],
            "early_n": r["early_n"],
            "late_n": r["late_n"],
            "delta": round(r["delta"], 4),
        }
        for r in by_champ.to_dicts()
    ]


def draft_shift(ctx: Context, team_id: str) -> dict[str, Any]:
    """The team's picks, bans and use of its main champions in each game of a series."""
    ctx.check_team(team_id)
    counts = _counts(ctx)
    pool = _main_pool_share(counts)
    mine = counts.filter(pl.col("team_id") == team_id)
    share = {r["game_number"]: r for r in pool.filter(pl.col("team_id") == team_id).to_dicts()}
    games_by_number: dict[int, int] = dict(
        mine.group_by("game_number").agg(pl.col("team_games").first()).rows()
    )
    games = []
    for g in GAMES:
        n = games_by_number.get(g, 0)
        rows = mine.filter(pl.col("game_number") == g)
        s = share.get(g)
        games.append(
            {
                "game_number": g,
                "games": n,
                "low_data": n < LOW_DATA_N,
                "picks": _top(rows, "pick", TOP_PICKS),
                "bans": _top(rows, "ban", TOP_BANS),
                "main_share": round(s["main_picks"] / s["picks"], 4) if s else None,
            }
        )
    early = sum(n for g, n in games_by_number.items() if g < LATE_FROM)
    late = sum(n for g, n in games_by_number.items() if g >= LATE_FROM)
    changes = _changes(mine, early, late) if early and late else []
    return {
        "team_id": team_id,
        "team": ctx.team_names[team_id],
        "games": games,
        "early_games": early,
        "late_games": late,
        "low_data": min(early, late) < LOW_DATA_N,
        "more_late": [c for c in changes if c["delta"] > 0 and c["late_n"] >= MIN_REPEAT][
            :TOP_CHANGES
        ],
        "less_late": [c for c in changes[::-1] if c["delta"] < 0 and c["early_n"] >= MIN_REPEAT][
            :TOP_CHANGES
        ],
    }
