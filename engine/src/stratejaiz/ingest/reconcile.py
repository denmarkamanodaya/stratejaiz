"""Bronze reconciliation against `meta/games.csv` and the per-series reports (P1 exit criteria).

Pure: takes frames and dicts, returns a summary with counts and ids only (never data rows).
"""

from __future__ import annotations

from typing import Any

import polars as pl


def finished_lol_games(meta_games: pl.DataFrame) -> pl.DataFrame:
    """LoL rows of `meta/games.csv` for finished games, with string ids."""
    return meta_games.filter(
        (pl.col("title") == "lol")
        & (pl.col("finished").cast(pl.String).str.to_lowercase() == "true")
    ).with_columns(pl.col("game_id").cast(pl.String), pl.col("winner_team_id").cast(pl.String))


def reconcile(
    final_box: pl.DataFrame, meta_games: pl.DataFrame, reports: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Compare bronze games and winners with meta, and roll up the per-series reports."""
    meta = finished_lol_games(meta_games)
    winners = (
        final_box.filter(pl.col("won") & pl.col("played"))
        .group_by("game_id")
        .agg(pl.col("team_id").unique().alias("winners"))
    )
    bronze_games = set(final_box["game_id"].unique().to_list())
    meta_games_set = set(meta["game_id"].to_list())
    joined = meta.join(winners, on="game_id", how="inner")
    wrong_winner = joined.filter(
        (pl.col("winners").list.len() != 1)
        | (pl.col("winners").list.first() != pl.col("winner_team_id"))
    )["game_id"].to_list()

    def flat(key: str) -> list[str]:
        return sorted(f"{sid}:{item}" for sid, r in reports.items() for item in r.get(key, []))

    kda = flat("kda_mismatches")
    return {
        "series": len(reports),
        "bronze_games": len(bronze_games),
        "meta_finished_games": len(meta_games_set),
        "missing_vs_meta": sorted(meta_games_set - bronze_games),
        "extra_vs_meta": sorted(bronze_games - meta_games_set),
        "winner_mismatches_vs_meta": sorted(wrong_winner),
        "games_without_one_winner": flat("games_without_one_winner"),
        "kda_mismatch_count": len(kda),
        "kda_players_checked": final_box.filter(pl.col("played")).height,
        "kda_mismatches_sample": kda[:50],
        "teams_not_5_players": flat("teams_not_5_players"),
        "rolled_back_games": flat("rolled_back_games"),
        "unmatched_reverts": sum(r.get("unmatched_reverts", 0) for r in reports.values()),
    }
