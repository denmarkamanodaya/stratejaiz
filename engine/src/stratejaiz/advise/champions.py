"""Champion pick, ban and win rates across the pro games (Champions screen). Pure.

Raw counts from the gold tables `champion_stats` and `patch_games`: one pick is one pro game.
Rates are "what pros did and how often it worked", not causes (hard rule 4).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.stats.core import patch_ordinal

LOW_DATA_N = 10


def champion_stats(ctx: Context, patch: str | None = None) -> dict[str, Any]:
    """Every champion's picks, bans, wins and rates, for all patches or one patch."""
    stats = ctx.table("champion_stats")
    per_patch = ctx.table("patch_games")
    # Two games have no patch in the feed: they count in "all patches" but have no filter entry.
    patches = (
        per_patch.filter(pl.col("patch").is_not_null())
        .sort(patch_ordinal(pl.col("patch")), descending=True)["patch"]
        .to_list()
    )
    if patch is not None:
        if patch not in patches:
            raise AdviceError("UNKNOWN_PATCH", f"no games on patch {patch}")
        stats = stats.filter(pl.col("patch") == patch)
        per_patch = per_patch.filter(pl.col("patch") == patch)
    games = int(per_patch["games"].sum())
    role_cols = [f"picks_{r}" for r in ROLES]
    totals = stats.group_by("champion").agg(pl.col("picks", "wins", "bans", *role_cols).sum())
    rows = []
    for r in totals.sort("picks", "bans", descending=True).to_dicts():
        role_picks = {role: int(r[f"picks_{role}"]) for role in ROLES}
        main = max(role_picks, key=role_picks.get) if r["picks"] else None
        rows.append(
            {
                "champion": r["champion"],
                "main_role": main,
                "role_picks": role_picks,
                "picks": int(r["picks"]),
                "wins": int(r["wins"]),
                "bans": int(r["bans"]),
                "pick_rate": round(r["picks"] / games, 4) if games else 0.0,
                "ban_rate": round(r["bans"] / games, 4) if games else 0.0,
                "presence": round((r["picks"] + r["bans"]) / games, 4) if games else 0.0,
                "win_rate": round(r["wins"] / r["picks"], 4) if r["picks"] else None,
                "low_data": int(r["picks"]) < LOW_DATA_N,
            }
        )
    return {"games": games, "patch": patch, "patches": patches, "rows": rows}
