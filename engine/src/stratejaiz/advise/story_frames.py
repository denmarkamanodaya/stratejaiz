"""`story_frames`: what Play the plan v2 animates (D-133, docs/design/play-the-plan-v2-mock.html).

For all ten champions, every 30 s from 0:00 to 35:00: median gold and level, the items most pro
games own by then, the next item and its usual time. Per phase, the map zone where the champion's
kills and deaths usually happen (side-free: lanes, river halves, own jungle half, base), so the
web can place each token on its own team's side. Power spikes with their median time. Team power
per frame = gold / 1000 + level x weight + spikes reached x weight (weights in Settings).

Pure over the context; every value carries n and low_data (hard rule 4).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.timeline import LOW_DATA_N, PHASES, TIMES, _PlayerTables
from stratejaiz.model.zones import zone_expr

SPIKE_LABEL = {
    "level_6": "Level 6",
    "item_1": "1st item",
    "item_2": "2nd item",
    "item_3": "3rd item",
}
# Side-free zone classes: a team's jungle half is its own top or bottom quadrant either way.
FOLD = {
    "jungle_blue_top": "jungle_top",
    "jungle_red_top": "jungle_top",
    "jungle_blue_bot": "jungle_bot",
    "jungle_red_bot": "jungle_bot",
    "base_blue": "base",
    "base_red": "base",
    "fountain": "base",
}


def _zones(ctx: Context, champion: str, role: str) -> list[dict[str, Any]]:
    """Per phase: the zone holding most of the champion's kills and deaths, with its share."""
    heat = ctx.table("heatmaps").filter(pl.col("champion") == champion, pl.col("role") == role)
    if not heat.height:
        return []
    by = (
        heat.with_columns(zone=zone_expr(pl.col("x"), pl.col("y")))
        .with_columns(pl.col("zone").replace(FOLD))
        .group_by("phase", "zone")
        .agg(pl.col("n_eff").sum().alias("w"), pl.col("n").sum().alias("events"))
        .with_columns(share=pl.col("w") / pl.col("w").sum().over("phase"))
        .sort(["phase", "w"], descending=[False, True])
    )
    out = []
    for phase in PHASES:
        rows = by.filter(pl.col("phase") == phase)
        if not rows.height:
            continue
        top = rows.row(0, named=True)
        n = int(rows["events"].sum())
        out.append(
            {
                "phase": phase,
                "zone": top["zone"],
                "share": round(float(top["share"]), 3),
                "n": n,
                "low_data": n < LOW_DATA_N,
            }
        )
    return out


def _spikes(ctx: Context, champion: str, role: str) -> list[dict[str, Any]]:
    rows = (
        ctx.table("power_spikes")
        .filter(pl.col("champion") == champion, pl.col("role") == role, pl.col("p50").is_not_null())
        .sort("p50")
        .to_dicts()
    )
    return [
        {
            "spike": r["spike"],
            "label": SPIKE_LABEL.get(r["spike"], r["spike"]),
            "t": round(r["p50"]),
            "wp_bump": None if r["wp_bump"] is None else round(float(r["wp_bump"]), 4),
            "n": int(r["n"]),
            "low_data": int(r["n"]) < LOW_DATA_N,
        }
        for r in rows
    ]


BOOTS = ("Boots", "Treads", "Greaves", "Steelcaps", "Shoes", "Swiftmarch")


def _one_per_slot(items: Iterable[str]) -> list[str]:
    """Most-owned items with at most one pair of boots and one Doran's starter: the inventory lists
    alternatives (Treads or Steelcaps), and one champion carries only one of each."""
    out, seen = [], set()
    for item in items:
        kind = (
            "boots"
            if any(b in item for b in BOOTS)
            else "doran"
            if item.startswith("Doran")
            else item
        )
        if kind not in seen:
            seen.add(kind)
            out.append(item)
    return out


def _frames(tables: _PlayerTables) -> list[dict[str, Any]]:
    out, gold, level = [], 500.0, 1.0
    for t in TIMES:
        g = tables.gold_at(t)
        lv = tables.level.get(t)
        gold = g["p50"] if g and g["p50"] is not None else gold
        level = float(lv["p50"]) if lv and lv["p50"] is not None else level
        inv = _one_per_slot(i["item"] for i in tables.inventory(t)["items"])
        nxt = tables.next_item(t)
        out.append(
            {
                "t": t,
                "gold": round(gold),
                "level": round(level, 1),
                "n": g["n"] if g else 0,
                "items": inv,
                "next_item": nxt["item"] if nxt else None,
                "next_s": int(nxt["typical_s"]) if nxt and nxt["typical_s"] is not None else None,
            }
        )
    return out


def _player(ctx: Context, team: str, pick: dict[str, Any], enemy: str | None) -> dict[str, Any]:
    champion, role = pick["champion"], pick["role"]
    tables = _PlayerTables(ctx, champion, role, enemy)
    frames = _frames(tables)
    n = max((f["n"] for f in frames), default=0)
    return {
        "team": team,
        "role": role,
        "champion": champion,
        "frames": frames,
        "zones": _zones(ctx, champion, role),
        "spikes": _spikes(ctx, champion, role),
        "n": n,
        "low_data": n < LOW_DATA_N,
    }


def team_power(
    players: list[dict[str, Any]], t_index: int, t: int, w_level: float, w_spike: float
) -> dict[str, float]:
    """One team's power at a frame: gold in thousands, plus weighted levels and spikes reached."""
    gold = sum(p["frames"][t_index]["gold"] for p in players)
    level = sum(p["frames"][t_index]["level"] for p in players)
    spikes = sum(1 for p in players for s in p["spikes"] if s["t"] <= t)
    return {
        "gold": gold,
        "level": round(level / max(1, len(players)), 2),
        "spikes": spikes,
        "power": round(gold / 1000 + level * w_level + spikes * w_spike, 3),
    }


def story_frames(
    ctx: Context, ours: list[dict[str, Any]], theirs: list[dict[str, Any]], side: str
) -> dict[str, Any]:
    """Animated story data for both comps (see module doc)."""
    enemy = {p["role"]: p["champion"] for p in theirs}
    friend = {p["role"]: p["champion"] for p in ours}
    our_p = [_player(ctx, "ours", p, enemy.get(p["role"])) for p in ours]
    their_p = [_player(ctx, "theirs", p, friend.get(p["role"])) for p in theirs]
    s = ctx.settings.story
    power = []
    for i, t in enumerate(TIMES):
        o = team_power(our_p, i, t, s.power_level_weight, s.power_spike_weight)
        th = team_power(their_p, i, t, s.power_level_weight, s.power_spike_weight)
        total = o["power"] + th["power"]
        power.append(
            {
                "t": t,
                "ours": o,
                "theirs": th,
                "share": round(o["power"] / total, 4) if total else 0.5,
            }
        )
    return {"side": side, "step_s": TIMES[1] - TIMES[0], "players": our_p + their_p, "power": power}
