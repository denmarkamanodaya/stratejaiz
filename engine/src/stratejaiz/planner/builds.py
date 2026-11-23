"""Build choice per player vs the enemy comp (P6 task 5). Pure over gold + static tables.

Core = the most common first-three completed items for the champion x role (P4 build paths).
Situational = items whose smoothed lift vs this enemy laner is >= 1.03 with enough support,
plus cues from the enemy comp: magic resist vs 3+ magic-damage champions, armor vs 3+
physical, Grievous Wounds vs 3+ healers (Data Dragon text; approximate). Each item carries its
pro purchase-time target (p50) when known.
"""

from __future__ import annotations

from typing import Any

import polars as pl

COMP_CUE = 3
MIN_LIFT = 1.03  # shrunk lifts near 1.00 are the base rate, not a counter
TOP_SITUATIONAL = 3
CUES = (
    ("magic", "SpellBlock", "vs magic-heavy comp"),
    ("physical", "Armor", "vs physical-heavy comp"),
)


def _timing(item_timing: pl.DataFrame, champion: str, role: str, item: str) -> float | None:
    row = item_timing.filter(
        pl.col("champion") == champion, pl.col("role") == role, pl.col("item") == item
    )
    return float(row["p50"][0]) if row.height else None


def build_for(
    player: dict[str, str],
    enemy_laner: str | None,
    their_comp: list[str],
    gold: dict[str, pl.DataFrame],
    items: pl.DataFrame,
    champions: pl.DataFrame,
) -> dict[str, Any]:
    """Core and situational items for one of our players (`champion`, `role`)."""
    champion, role = player["champion"], player["role"]
    paths = gold["build_paths"].filter(pl.col("champion") == champion, pl.col("role") == role)
    core = paths.sort("rank").head(1).to_dicts()
    situational: list[dict[str, Any]] = []
    if enemy_laner:
        lifts = (
            gold["item_lift"]
            .filter(
                pl.col("champion") == champion,
                pl.col("role") == role,
                pl.col("enemy") == enemy_laner,
                ~pl.col("below_support"),
                pl.col("lift") >= MIN_LIFT,
            )
            .sort("lift", descending=True)
            .head(TOP_SITUATIONAL)
        )
        for r in lifts.to_dicts():
            situational.append(
                {"item": r["item"], "why": f"lift {r['lift']:.2f} vs {enemy_laner}", "n": r["n"]}
            )
    theirs = champions.filter(pl.col("name").is_in(their_comp))
    built = gold["item_timing"].filter(pl.col("champion") == champion, pl.col("role") == role)
    tagged = built.join(items.select(pl.col("name").alias("item"), "tags", "grievous"), on="item")
    for dmg, tag, why in CUES:
        if (theirs["damage_type"] == dmg).sum() >= COMP_CUE:
            pick = (
                tagged.filter(pl.col("tags").list.contains(tag))
                .sort("share", descending=True)
                .head(1)
            )
            situational += [{"item": r["item"], "why": why, "n": r["n"]} for r in pick.to_dicts()]
    if theirs["heals"].sum() >= COMP_CUE:
        pick = tagged.filter(pl.col("grievous")).sort("share", descending=True).head(1)
        situational += [
            {"item": r["item"], "why": "Grievous Wounds vs healers (approximate)", "n": r["n"]}
            for r in pick.to_dicts()
        ]
    seen: set[str] = set()
    unique = []
    for s in situational:
        if s["item"] not in seen:
            seen.add(s["item"])
            unique.append(
                {**s, "target_s": _timing(gold["item_timing"], champion, role, s["item"])}
            )
    return {"champion": champion, "role": role, "core": core, "situational": unique}
