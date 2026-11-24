"""Data receipts (D-135, docs/design/story-upgrades-mock.html, upgrade 7). Pure.

Where a card's numbers come from: how many games, which patch span, the team's last game, and
whether any of those games fall in the two newest patches of the data (`fresh`).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context, cache_key, memo
from stratejaiz.stats.core import patch_ordinal

FRESH_PATCHES = 2
CHAMPION_KINDS = {"comfort", "most_played", "best_record"}  # cards about their games on one pick


def _newest(ctx: Context) -> set[str]:
    def build() -> list[str]:
        p = ctx.table("patch_games").with_columns(o=patch_ordinal(pl.col("patch"))).sort("o")
        return p["patch"].tail(FRESH_PATCHES).to_list()

    return set(memo(ctx, cache_key("newest_patches"), build))


def _span(patches: list[str]) -> str:
    if not patches:
        return "no patch data"
    o = pl.DataFrame({"p": patches}).with_columns(o=patch_ordinal(pl.col("p"))).sort("o")["p"]
    return o[0] if o[0] == o[-1] else f"{o[0]}–{o[-1]}"  # noqa: RUF001 - an en dash reads as a range


def team_receipt(ctx: Context, team: str) -> dict[str, Any]:
    """The team's games, patch span, last game date and freshness."""

    def build() -> dict[str, Any]:
        t = ctx.table("teams").filter(pl.col("team_id") == team)
        patches = (
            ctx.table("team_role_champions").filter(pl.col("team_id") == team)["patch"].unique()
        ).to_list()
        last = str(t["last_game"][0])[:10] if t.height and t["last_game"][0] else None
        return {
            "games": int(t["games"][0]) if t.height else 0,
            "patches": _span(patches),
            "last_game": last,
            "fresh": bool(set(patches) & _newest(ctx)),
        }

    return memo(ctx, cache_key("team_receipt", team), build)


def champion_receipt(ctx: Context, team: str, champion: str) -> dict[str, Any]:
    """The team's games on one champion, their patch span and freshness."""
    rows = ctx.table("team_role_champions").filter(
        pl.col("team_id") == team, pl.col("champion") == champion
    )
    patches = rows["patch"].unique().to_list()
    return {
        "games": int(rows["picks"].sum()),
        "patches": _span(patches),
        "last_game": None,
        "fresh": bool(set(patches) & _newest(ctx)),
    }


def with_receipts(ctx: Context, team: str, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each card's evidence gains its receipt: the champion's games for pick cards, else the
    team's."""
    base = team_receipt(ctx, team)
    for c in cards:
        champ = c.get("champion") if c["kind"] in CHAMPION_KINDS else None
        c["evidence"] = {
            **c["evidence"],
            "receipt": champion_receipt(ctx, team, champ) if champ else base,
        }
    return cards
