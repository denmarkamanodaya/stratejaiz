"""Build Lab: a champion's pro build, the items that beat it, and its best and worst teammates.

Pure over gold + static tables. Sources:
- build: the top `build_paths` row (first three completed items) with `item_timing` clocks;
  boots from `inventory_by_minute` (upgraded boots owned at 20:00; basic Boots are not tracked).
- counter: `item_lift` rows where this champion is the lane enemy. With `vs`, that builder only;
  otherwise every builder in the role, pooled as an n-weighted mean lift. Only rows with enough
  support (n >= 8) count, and only pooled lifts >= MIN_LIFT are listed (same rule as the planner).
- synergy: `champion_synergy`, re-shrunk with the Settings K (usage prior games).
Every number carries its n; rates are what pros did and how often it worked, not causes.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.planner.builds import MIN_LIFT
from stratejaiz.stats.core import LOW_DATA_N

CORE_ITEMS = 3
BOOTS_AT_S = 1200  # boots are read from the 20:00 inventory
BOOTS_CLASS = "boots"
BASIC_BOOTS_MAX_COST = 300
TOP_COUNTERS = 5
TOP_PARTNERS = 3


def _check_role(role: str) -> None:
    if role not in ROLES:
        raise AdviceError("UNKNOWN_ROLE", f"unknown role: {role}")


def _core(ctx: Context, champion: str, role: str) -> dict[str, Any] | None:
    paths = ctx.table("build_paths").filter(pl.col("champion") == champion, pl.col("role") == role)
    if not paths.height:
        return None
    top = paths.sort("rank").row(0, named=True)
    n = int(top["n"])
    return {
        "items": top["path"].split(" > ")[:CORE_ITEMS],
        "n": n,
        "wins": round(top["wr"] * n),
        "win_rate": round(top["wr"], 4),
        "share": round(top["freq"], 4),
        "low_data": n < LOW_DATA_N,
    }


def _timings(ctx: Context, champion: str, role: str, items: list[str]) -> list[dict[str, Any]]:
    t = ctx.table("item_timing").filter(
        pl.col("champion") == champion, pl.col("role") == role, pl.col("item").is_in(items)
    )
    by_item = {r["item"]: r for r in t.to_dicts()}
    out = []
    for item in items:
        r = by_item.get(item)
        n = int(r["n"]) if r else 0
        out.append(
            {
                "item": item,
                "p50_s": round(r["p50"]) if r and r["p50"] is not None else None,
                "share": round(r["share"], 4) if r else None,
                "n": n,
                "low_data": n < LOW_DATA_N,
            }
        )
    return out


def _boots(ctx: Context, champion: str, role: str) -> dict[str, Any] | None:
    """Most-owned upgraded boots at 20:00, and the first tick half of those owners had them."""
    static = ctx.engine.static_items
    if not static.height or "class" not in static.columns:
        return None
    boots = static.filter(pl.col("class") == BOOTS_CLASS, pl.col("cost") > BASIC_BOOTS_MAX_COST)[
        "name"
    ].to_list()
    inv = ctx.table("inventory_by_minute").filter(
        pl.col("champion") == champion, pl.col("role") == role, pl.col("item").is_in(boots)
    )
    at = inv.filter(pl.col("t") == BOOTS_AT_S).sort("share", "n", descending=True)
    if not at.height:
        return None
    top = at.row(0, named=True)
    half = (
        inv.filter(pl.col("item") == top["item"], pl.col("n") * 2 >= top["n"])
        .sort("t")["t"]
        .to_list()
    )
    n = int(top["n"])
    return {
        "item": top["item"],
        "share": round(top["share"], 4),
        "n": n,
        "games": int(top["games"]),
        "p50_s": half[0] if half else None,
        "low_data": n < LOW_DATA_N,
    }


def build_of(ctx: Context, champion: str, role: str) -> dict[str, Any]:
    """Core path, boots and core item clocks; empty (n 0) when the pros never played it."""
    core = _core(ctx, champion, role)
    items = core["items"] if core else []
    return {
        "core": core,
        "boots": _boots(ctx, champion, role),
        "timings": _timings(ctx, champion, role, items),
    }


def counter_items(ctx: Context, champion: str, role: str, vs: str | None) -> list[dict[str, Any]]:
    """Items that won more often when built against `champion` in its lane, best lift first."""
    rows = ctx.table("item_lift").filter(
        pl.col("enemy") == champion, pl.col("role") == role, ~pl.col("below_support")
    )
    if vs is not None:
        rows = rows.filter(pl.col("champion") == vs)
    pooled = (
        rows.group_by("item")
        .agg(
            ((pl.col("lift") * pl.col("n")).sum() / pl.col("n").sum()).alias("lift"),
            pl.col("n").sum().alias("n"),
            pl.col("champion").n_unique().alias("builders"),
        )
        .filter(pl.col("lift") >= MIN_LIFT)
        .sort(["lift", "n", "item"], descending=[True, True, False])
        .head(TOP_COUNTERS)
    )
    return [
        {
            "item": r["item"],
            "lift": round(r["lift"], 3),
            "n": int(r["n"]),
            "builders": int(r["builders"]),
            "low_data": r["n"] < LOW_DATA_N,
        }
        for r in pooled.to_dicts()
    ]


def synergy_of(ctx: Context, champion: str, role: str) -> dict[str, list[dict[str, Any]]]:
    """Best and worst teammates by shrunk win rate (K from Settings); low data flagged, kept."""
    k = ctx.settings.usage.prior_games
    rows = (
        ctx.table("champion_synergy")
        .filter(pl.col("champion") == champion, pl.col("role") == role)
        .with_columns(shrunk=(pl.col("wins") + k * pl.col("prior")) / (pl.col("n") + k))
    )
    out = [
        {
            "partner": r["partner"],
            "partner_role": r["partner_role"],
            "n": int(r["n"]),
            "wins": int(r["wins"]),
            "win_rate": round(r["win_rate"], 4),
            "win_rate_shrunk": round(r["shrunk"], 4),
            "prior": round(r["prior"], 4),
            "low_data": bool(r["low_data"]),
        }
        for r in rows.to_dicts()
    ]
    out.sort(key=lambda r: (-r["win_rate_shrunk"], -r["n"], r["partner"]))
    best = out[:TOP_PARTNERS]
    worst = [r for r in reversed(out) if r not in best][:TOP_PARTNERS]
    return {"best": best, "worst": worst}


def champion_lab(ctx: Context, champion: str, role: str, vs: str | None) -> dict[str, Any]:
    """The Build Lab for one champion in one role, optionally against one builder."""
    ctx.check_champion(champion)
    _check_role(role)
    if vs is not None:
        ctx.check_champion(vs)
    return {
        "champion": champion,
        "role": role,
        "vs": vs,
        "build": build_of(ctx, champion, role),
        "counter": counter_items(ctx, champion, role, vs),
        "synergy": synergy_of(ctx, champion, role),
        "k": float(ctx.settings.usage.prior_games),
    }


def pick_builds(ctx: Context, picks: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Each drafted champion's usual build; unknown champion or role gives an empty entry."""
    out = []
    for p in picks:
        champion, role = p["champion"], p["role"]
        known = champion in ctx.champions and role in ROLES
        core = _core(ctx, champion, role) if known else None
        boots = _boots(ctx, champion, role) if known else None
        items = core["items"] if core else []
        first = _timings(ctx, champion, role, items[:1]) if items else []
        out.append(
            {
                "champion": champion,
                "role": role,
                "items": items,
                "boots": boots["item"] if boots else None,
                "first_item_s": first[0]["p50_s"] if first else None,
                "n": core["n"] if core else 0,
                "win_rate": core["win_rate"] if core else None,
                "low_data": (core["n"] if core else 0) < LOW_DATA_N,
            }
        )
    return out
