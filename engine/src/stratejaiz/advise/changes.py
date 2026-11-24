"""What changed (D-137, docs/design/story-upgrades-mock.html, upgrade 5). Pure.

A team's latest RECENT_PATCHES patches against all its earlier patches:

- rates from `org_matchups` (win rate, first dragon, first Baron): recent vs before, with a 95%
  Newcombe interval on the difference of two proportions (Wilson score intervals combined, so it
  holds at 0% / 100% and small n; audit L3) and `certainty` clear/maybe (clear = the interval
  excludes 0); fewer than 10 games on either side is flagged low data, never hidden;
- new in their pool: a champion with 3+ recent picks in a role and none before.

Each rate carries its per-patch series, so the web can draw the trend. Patch decay (D-74) still
weights every other table; this view exists so a change shows as a change.
"""

from __future__ import annotations

import math
from typing import Any

import polars as pl

from stratejaiz.advise.certainty import wilson
from stratejaiz.advise.context import Context
from stratejaiz.advise.receipt import _span
from stratejaiz.stats.core import patch_ordinal

RECENT_PATCHES = 3
LOW_DATA_N = 10
NEW_PICKS = 3
RATES = (
    ("wins", "Win rate"),
    ("first_dragon", "First dragon taken"),
    ("first_baron", "First Baron taken"),
)


def diff_interval(k1: float, n1: int, k2: float, n2: int) -> tuple[float, float, float]:
    """Difference of two proportions (recent minus before) with a 95% Newcombe interval (method
    10: each rate's Wilson score interval, combined as a square-root sum)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(p1, n1)
    l2, u2 = wilson(p2, n2)
    d = p1 - p2
    lo = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return d, lo, hi


def what_changed(ctx: Context, team: str) -> dict[str, Any]:
    """Recent vs earlier habits for one team (see module doc)."""
    ctx.check_team(team)
    m = (
        ctx.table("org_matchups")
        .filter(pl.col("team_id") == team)
        .group_by("patch")
        .agg(pl.col("games", "wins", "first_dragon", "first_baron").sum())
        .with_columns(o=patch_ordinal(pl.col("patch")))
        .sort("o")
    )
    patches = m["patch"].to_list()
    if len(patches) < 2:
        return {"recent": None, "before": None, "items": []}
    recent = set(patches[-RECENT_PATCHES:]) if len(patches) > RECENT_PATCHES else {patches[-1]}
    r = m.filter(pl.col("patch").is_in(list(recent)))
    b = m.filter(~pl.col("patch").is_in(list(recent)))
    n1, n2 = int(r["games"].sum()), int(b["games"].sum())
    items = []
    for col, label in RATES:
        if not n1 or not n2:
            break
        k1, k2 = float(r[col].sum()), float(b[col].sum())
        d, lo, hi = diff_interval(k1, n1, k2, n2)
        items.append(
            {
                "kind": col,
                "label": label,
                "recent": round(k1 / n1, 4),
                "before": round(k2 / n2, 4),
                "delta": round(d, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "certainty": "clear" if lo > 0 or hi < 0 else "maybe",
                "n_recent": n1,
                "n_before": n2,
                "low_data": min(n1, n2) < LOW_DATA_N,
                "series": [
                    {"patch": p, "value": round(v / g, 4) if g else None, "n": int(g)}
                    for p, v, g in zip(m["patch"], m[col], m["games"], strict=True)
                ],
            }
        )
    items.sort(key=lambda i: (i["certainty"] != "clear", -abs(i["delta"])))
    return {
        "recent": _span(sorted(recent, key=lambda p: patches.index(p))),
        "before": _span([p for p in patches if p not in recent]),
        "items": items,
        "new_picks": _new_picks(ctx, team, recent),
    }


def _new_picks(ctx: Context, team: str, recent: set[str]) -> list[dict[str, Any]]:
    trc = ctx.table("team_role_champions").filter(pl.col("team_id") == team)
    now = (
        trc.filter(pl.col("patch").is_in(list(recent)))
        .group_by("role", "champion")
        .agg(pl.col("picks").sum())
    )
    before = set(
        trc.filter(~pl.col("patch").is_in(list(recent)))
        .select(pl.concat_str("role", pl.lit(":"), "champion"))
        .to_series()
        .to_list()
    )
    role_games = (
        trc.filter(pl.col("patch").is_in(list(recent)))
        .group_by("role")
        .agg(pl.col("picks").sum().alias("games"))
    )
    games = dict(zip(role_games["role"], role_games["games"], strict=True))
    out = [
        {
            "role": row["role"],
            "champion": row["champion"],
            "picks": int(row["picks"]),
            "role_games": int(games.get(row["role"], 0)),
            "low_data": int(games.get(row["role"], 0)) < LOW_DATA_N,
        }
        for row in now.sort("picks", descending=True).to_dicts()
        if row["picks"] >= NEW_PICKS and f"{row['role']}:{row['champion']}" not in before
    ]
    return out[:3]
