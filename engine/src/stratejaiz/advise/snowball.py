"""Snowball and comeback rates with their true sample sizes (audit 2026-11-24, H2, H3, M3). Pure.

    lead_conversion = games won after leading by 2,000+ gold at 15:00 / games led (lead15_games)
    comeback_rate   = games won after trailing by 2,000+ at 15:00   / games trailed (behind15_games)

n, the interval and the low-data flag use those game counts, never all of a team's games. A team
that never led (or never trailed) has no rate (None) and its card or condition is skipped. The
league baseline is pooled over every team (sum of wins / sum of games), so a team with three
games weighs three games, not as much as a team with a hundred.

Gold built before `lead15_games` / `behind15_games` existed falls back to all games as n (the old
behaviour) until it is rebuilt; wins fall back to rate x games.
"""

from __future__ import annotations

from typing import Any

import polars as pl

LOW_DATA_N = 10
KINDS = (("lead", "lead_conversion", "lead15"), ("behind", "comeback_rate", "behind15"))


def _part(row: dict[str, Any], rate_col: str, prefix: str) -> dict[str, Any] | None:
    rate = row.get(rate_col)
    if rate is None:
        return None
    games = row.get(f"{prefix}_games")
    n = int(games) if games is not None else int(row.get("n") or 0)
    if n <= 0:
        return None
    wins = row.get(f"{prefix}_wins")
    w = int(wins) if wins is not None else round(float(rate) * n)
    return {"rate": float(rate), "n": n, "wins": w, "low_data": n < LOW_DATA_N}


def parts(row: dict[str, Any]) -> dict[str, dict[str, Any] | None]:
    """{"lead": ..., "behind": ...}: each {rate, n, wins, low_data}, or None without a rate."""
    return {kind: _part(row, rate_col, prefix) for kind, rate_col, prefix in KINDS}


def league(table: pl.DataFrame) -> dict[str, float | None]:
    """Pooled league rates over every team: {"lead": ..., "behind": ...} (None without games)."""
    out: dict[str, float | None] = {}
    rows = table.to_dicts()
    for kind, rate_col, prefix in KINDS:
        found = [p for r in rows if (p := _part(r, rate_col, prefix))]
        games = sum(p["n"] for p in found)
        out[kind] = sum(p["wins"] for p in found) / games if games else None
    return out
