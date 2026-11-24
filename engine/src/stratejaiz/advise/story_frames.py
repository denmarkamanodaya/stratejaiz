"""`story_frames`: what Play the plan v2 animates (D-133, docs/design/play-the-plan-v2-mock.html).

For all ten champions, every 30 s from 0:00 to 35:00: median gold and level, the items most pro
games own by then, the next item and its usual time. Per phase, the map zone where the champion's
kills and deaths usually happen (side-free: lanes, river halves, own jungle half, base), so the
web can place each token on its own team's side; `spots` (D-137) give the actual usual fight spot
per phase from `fight_spots` (red-side games mirrored onto blue at build time), placed on the
team's own side. Power spikes with their median time. Team power
per frame = the trained win model's chance given the clock and the expected gold gap (D-134).

Pure over the context; every value carries n and low_data (hard rule 4).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.state import state_vector
from stratejaiz.advise.timeline import LOW_DATA_N, PHASES, TIMES, _PlayerTables
from stratejaiz.model.zones import MAP_MAX, zone_expr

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


SPOT_HEXES = 6  # a phase's spot = share-weighted centre of its top hexes (one hex is noisy)
SPOT_RADIUS = 1600  # game units around the busiest hex


def _spots(ctx: Context, champion: str, role: str, side: str) -> list[dict[str, Any]]:
    """Per phase: where the champion's kills and deaths usually happen, on its own side (A7).
    `fight_spots` is stored as seen from blue; a red-side team gets the mirror back."""
    rows = ctx.table("fight_spots").filter(pl.col("champion") == champion, pl.col("role") == role)
    out = []
    for phase in PHASES:
        ranked = rows.filter(pl.col("phase") == phase).sort("share", descending=True)
        if not ranked.height:
            continue
        ax, ay = float(ranked["x"][0]), float(ranked["y"][0])
        # The busiest hex anchors the spot; only its neighbours (within SPOT_RADIUS) are averaged,
        # so two separate hot areas never average into an empty spot between them.
        top = ranked.filter(
            ((pl.col("x") - ax) ** 2 + (pl.col("y") - ay) ** 2) <= SPOT_RADIUS**2
        ).head(SPOT_HEXES)
        w = float(top["share"].sum())
        x = float((top["x"] * top["share"]).sum() / w)
        y = float((top["y"] * top["share"]).sum() / w)
        if side == "red":
            x, y = MAP_MAX - y, MAP_MAX - x
        n = int(top["n_total"][0])
        out.append(
            {
                "phase": phase,
                "x": round(x),
                "y": round(y),
                "share": round(w, 3),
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


def _player(
    ctx: Context, team: str, pick: dict[str, Any], enemy: str | None, side: str
) -> dict[str, Any]:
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
        "spots": _spots(ctx, champion, role, side),
        "spikes": _spikes(ctx, champion, role),
        "n": n,
        "low_data": n < LOW_DATA_N,
    }


def team_totals(players: list[dict[str, Any]], t_index: int, t: int) -> dict[str, Any]:
    """One team's median gold, average level and power spikes reached at a frame."""
    gold = sum(p["frames"][t_index]["gold"] for p in players)
    level = sum(p["frames"][t_index]["level"] for p in players)
    return {
        "gold": gold,
        "level": round(level / max(1, len(players)), 2),
        "spikes": sum(1 for p in players for s in p["spikes"] if s["t"] <= t),
    }


def power_curve(ctx: Context, gold_diffs: list[float], side: str) -> list[float]:
    """Win chance from the expected state at each frame: the trained win model (M1) given the
    clock and our expected gold gap, everything else even. One batched prediction (D-134)."""
    states = np.vstack(
        [state_vector(t, side, {"gold_diff": g}) for t, g in zip(TIMES, gold_diffs, strict=True)]
    )
    return [round(float(p), 4) for p in ctx.engine.m1.predict(states)]


def story_frames(
    ctx: Context, ours: list[dict[str, Any]], theirs: list[dict[str, Any]], side: str
) -> dict[str, Any]:
    """Animated story data for both comps (see module doc)."""
    enemy = {p["role"]: p["champion"] for p in theirs}
    friend = {p["role"]: p["champion"] for p in ours}
    their_side = "red" if side == "blue" else "blue"
    our_p = [_player(ctx, "ours", p, enemy.get(p["role"]), side) for p in ours]
    their_p = [_player(ctx, "theirs", p, friend.get(p["role"]), their_side) for p in theirs]
    totals = [(team_totals(our_p, i, t), team_totals(their_p, i, t)) for i, t in enumerate(TIMES)]
    shares = power_curve(ctx, [o["gold"] - th["gold"] for o, th in totals], side)
    power = [
        {"t": t, "ours": o, "theirs": th, "share": s}
        for t, (o, th), s in zip(TIMES, totals, shares, strict=True)
    ]
    return {"side": side, "step_s": TIMES[1] - TIMES[0], "players": our_p + their_p, "power": power}
