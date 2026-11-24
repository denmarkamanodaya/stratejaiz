"""Usage score: how effective a team is with a champion, from its games and wins (D-108). Pure.

    shrunk_wr = (wins + K * base_wr) / (games + K)      base_wr: the champion's win rate in that
                                                        role, all teams (role_base_rates)
    volume    = min(games, games_cap) / games_cap
    score     = 100 * (w * shrunk_wr + (1 - w) * volume)

w, K, games_cap and min_games come from Settings (one central place the owner can tune).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, Context, cache_key, memo
from stratejaiz.advise.team_champions import role_base_rates
from stratejaiz.settings import UsageSettings

LOW_DATA_N = 10


def _window(frame: pl.DataFrame, patch: str | None) -> pl.DataFrame:
    return frame if patch is None else frame.filter(pl.col("patch") == patch)


def score_parts(games: int, wins: int, base_wr: float, s: UsageSettings) -> dict[str, Any]:
    """The usage score and every part behind it, for one team-champion record."""
    shrunk = (
        (wins + s.prior_games * base_wr) / (games + s.prior_games)
        if games + s.prior_games
        else base_wr
    )
    volume = min(games, s.games_cap) / s.games_cap
    score = 100 * (s.weight_win_rate * shrunk + (1 - s.weight_win_rate) * volume)
    return {
        "games": games,
        "wins": wins,
        "win_rate": round(wins / games, 4) if games else None,
        "shrunk_wr": round(shrunk, 4),
        "base_wr": round(base_wr, 4),
        "volume": round(volume, 4),
        "score": round(score, 1),
        "n": games,
        "low_data": games < LOW_DATA_N,
    }


def role_scores(
    ctx: Context, team_id: str, patch: str | None, s: UsageSettings | None = None
) -> pl.DataFrame:
    """Every (role, champion) the team picked in the window with games, wins and the champion's
    win rate in that role (the shrink prior, audit L5)."""
    base = role_base_rates(ctx, patch).select("champion", "role", "base_wr")
    rows = (
        _window(ctx.table("team_role_champions").filter(pl.col("team_id") == team_id), patch)
        .group_by("role", "champion")
        .agg(pl.col("picks").sum().alias("games"), pl.col("wins").sum())
        .join(base, on=["champion", "role"], how="left")
        .with_columns(pl.col("base_wr").fill_null(0.5))
    )
    return rows


def scored(
    ctx: Context, team_id: str, patch: str | None, s: UsageSettings | None = None
) -> list[dict[str, Any]]:
    """All of the team's (role, champion) records with usage scores, best first."""
    if s is None:
        return memo(
            ctx, cache_key("scored", team_id, patch), lambda: _scored(ctx, team_id, patch, None)
        )
    return _scored(ctx, team_id, patch, s)


def _scored(
    ctx: Context, team_id: str, patch: str | None, s: UsageSettings | None
) -> list[dict[str, Any]]:
    settings = s or ctx.settings.usage
    out = []
    for r in role_scores(ctx, team_id, patch).to_dicts():
        parts = score_parts(int(r["games"]), int(r["wins"]), float(r["base_wr"]), settings)
        out.append({"role": r["role"], "champion": r["champion"], **parts})
    out.sort(key=lambda x: (x["games"] < settings.min_games, -x["score"], -x["games"]))
    return out


def top_by_role(
    ctx: Context, team_id: str, patch: str | None, per_role: int, s: UsageSettings | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Each role's best champions by usage score (eligible ones first)."""
    rows = scored(ctx, team_id, patch, s)
    return {role: [r for r in rows if r["role"] == role][:per_role] for role in ROLES}


def likely_lineup(
    ctx: Context, team_id: str, patch: str | None, blocked: set[str], s: UsageSettings | None = None
) -> list[dict[str, Any]]:
    """One champion per role by usage score: highest scores first, no champion twice, none blocked,
    only champions with at least `min_games` games for this team in the window."""
    settings = s or ctx.settings.usage
    rows = [
        r
        for r in scored(ctx, team_id, patch, settings)
        if r["games"] >= settings.min_games and r["champion"] not in blocked
    ]
    rows.sort(key=lambda r: (-r["score"], -r["games"]))
    chosen: dict[str, dict[str, Any]] = {}
    taken: set[str] = set()
    for r in rows:
        if r["role"] in chosen or r["champion"] in taken:
            continue
        chosen[r["role"]] = r
        taken.add(r["champion"])
    return [
        {"role": role, **chosen[role]} if role in chosen else {"role": role, "champion": None}
        for role in ROLES
    ]


def most_played_lineup(
    ctx: Context, team_id: str, patch: str | None, blocked: set[str], s: UsageSettings | None = None
) -> list[dict[str, Any]]:
    """One champion per role by how often the team picked it there (D-131): most games first, then
    wins, then usage score; no champion twice, none blocked. "Who they play" means what they pick
    most; the usage-score lineup (likely_lineup) answers "what they play best"."""
    rows = [r for r in scored(ctx, team_id, patch, s) if r["champion"] not in blocked]
    rows.sort(key=lambda r: (-r["games"], -r["wins"], -r["score"]))
    chosen: dict[str, dict[str, Any]] = {}
    taken: set[str] = set()
    for r in rows:
        if r["role"] in chosen or r["champion"] in taken:
            continue
        chosen[r["role"]] = r
        taken.add(r["champion"])
    return [
        {"role": role, **chosen[role]} if role in chosen else {"role": role, "champion": None}
        for role in ROLES
    ]
