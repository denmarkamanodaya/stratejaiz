"""Item clock (P7, docs/03-models.md "Item clock"). Pure over gold + static tables.

On track = clock vs the pro median purchase time of the next core item; minutes to afford =
(cost - gold) / the role's median gold per minute at this minute. Counter items = lift vs the
enemy laner (>= 1.03, min support 8).

The next core item is the first one (by median time) the player doesn't own yet when `owned` is
given, so "behind" (clock more than a minute past its median) can fire (audit L4). Without
`owned`, items whose median is over a minute past are taken as bought, and the status reads
"on track".
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.planner.builds import MIN_LIFT

BEHIND_MARGIN_S = 60


def item_clock(
    ctx: Context,
    champion: str,
    role: str,
    enemy: str | None,
    clock_s: int,
    gold: int,
    owned: list[str] | None = None,
) -> dict[str, Any]:
    """Next core item, on-track status, minutes to afford, and counter items vs the enemy."""
    timing = ctx.table("item_timing").filter(
        pl.col("champion") == champion, pl.col("role") == role, pl.col("share") >= 0.25
    )
    if owned is None:
        upcoming = timing.filter(pl.col("p50") >= clock_s - BEHIND_MARGIN_S)
    else:
        upcoming = timing.filter(~pl.col("item").is_in(owned))
    upcoming = upcoming.sort("p50")
    items = ctx.engine.static_items.select(pl.col("name").alias("item"), "cost")
    nxt = upcoming.join(items, on="item", how="left").head(1).to_dicts()
    minute = (clock_s // 60) * 60
    rate_row = ctx.table("gold_curves").filter(pl.col("role") == role, pl.col("t") == minute)
    rate = (
        float(rate_row["gold_per_min"][0])
        if rate_row.height and rate_row["gold_per_min"][0]
        else None
    )
    out: dict[str, Any] = {"champion": champion, "role": role, "clock_s": clock_s, "gold": gold}
    if nxt:
        n = nxt[0]
        cost = n["cost"]
        need = max((cost or 0) - gold, 0)
        out["next_item"] = {
            "item": n["item"],
            "cost": cost,
            "typical_s": round(n["p50"]),
            "n": int(n["n"]),
            "status": "behind" if clock_s > n["p50"] + BEHIND_MARGIN_S else "on track",
            "minutes_to_afford": round(need / rate, 1) if rate and rate > 0 else None,
        }
    if enemy:
        lifts = (
            ctx.table("item_lift")
            .filter(
                pl.col("champion") == champion,
                pl.col("role") == role,
                pl.col("enemy") == enemy,
                ~pl.col("below_support"),
                pl.col("lift") >= MIN_LIFT,
            )
            .sort("lift", descending=True)
            .head(3)
        )
        out["counter_items"] = [
            {"item": r["item"], "lift": round(r["lift"], 3), "n": int(r["n"])}
            for r in lifts.to_dicts()
        ]
    return out
