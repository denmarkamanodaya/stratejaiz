"""Dragons and Herald report for one team (D-116, docs/design/dragons-herald-mock.html). Pure.

Dragon soul by element (share of each element's drakes the team takes in its games, soul record),
first drake, soul and Elder rates, and where and when the team releases Herald, compared with the
league. Every number carries n; counts are plain sums over all games.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.model.zones import MAP_MAX
from stratejaiz.settings import DragonSettings
from stratejaiz.stats.vision import LEAGUE

LOW_DATA_N = 10
FIGHT_FOR = DragonSettings().fight_for  # default: 60%+ of an element's drakes (Settings, D-152)
GIVE_UP = DragonSettings().give_up  # default: 40% or less
LANES = ("mid", "bot", "top", "river", "other")
LANE_LANES = {"mid", "bot", "top"}  # conversion is defined only for drops in a lane


def _rate(a: float, b: float) -> float | None:
    return round(a / b, 4) if b else None


def _elements(ctx: Context, team: str) -> list[dict[str, Any]]:
    e = ctx.table("drake_elements")
    league = {r["element"]: r for r in e.filter(pl.col("team_id") == LEAGUE).to_dicts()}
    out = []
    for r in e.filter(pl.col("team_id") == team).sort("element").to_dicts():
        lg = league.get(r["element"], {})
        out.append(
            {
                "element": r["element"],
                "drakes": int(r["drakes"]),
                "taken": int(r["taken"]),
                "share": _rate(r["taken"], r["drakes"]),
                "soul_games": int(r["soul_games"]),
                "soul_wins": int(r["soul_wins"]),
                "soul_wr": _rate(r["soul_wins"], r["soul_games"]),
                "league_soul_games": int(lg.get("soul_games", 0)),
                "league_soul_wr": _rate(lg.get("soul_wins", 0), lg.get("soul_games", 0)),
                "low_data": int(r["drakes"]) < LOW_DATA_N,
            }
        )
    return out


def _summary(ctx: Context, team: str) -> dict[str, Any] | None:
    s = ctx.table("drake_summary").filter(pl.col("team_id") == team)
    if not s.height:
        return None
    r = s.row(0, named=True)
    return {
        "games": int(r["games"]),
        "first_drake_share": _rate(r["first_taken"], r["games"]),
        "soul_share": _rate(r["soul_games"], r["games"]),
        "soul_games": int(r["soul_games"]),
        "soul_s_p50": None if r["soul_s_p50"] is None else round(r["soul_s_p50"]),
        "elder_games": int(r["elder_games"]),
        "elder_taken": int(r["elder_taken"]),
        "elder_share": _rate(r["elder_taken"], r["elder_games"]),
    }


def _herald(ctx: Context, team: str, mirror: bool) -> dict[str, Any]:
    d = ctx.table("herald_drops")
    mine = {r["lane"]: r for r in d.filter(pl.col("team_id") == team).to_dicts()}
    league = {r["lane"]: r for r in d.filter(pl.col("team_id") == LEAGUE).to_dicts()}
    total = sum(r["drops"] for r in mine.values())
    league_total = sum(r["drops"] for r in league.values())
    lanes = []
    for lane in LANES:
        r, lg = mine.get(lane), league.get(lane)
        drops = int(r["drops"]) if r else 0
        lanes.append(
            {
                "lane": lane,
                "drops": drops,
                "share": _rate(drops, total),
                "league_share": _rate(lg["drops"], league_total) if lg else None,
                "t_p50": round(r["t_p50"]) if r and r["t_p50"] is not None else None,
                "delay_p50": round(r["delay_p50"]) if r and r["delay_p50"] is not None else None,
                "converted": int(r["converted"]) if r and lane in LANE_LANES else None,
                "conversion": _rate(r["converted"], drops) if r and lane in LANE_LANES else None,
                "low_data": drops < LOW_DATA_N,
            }
        )
    lanes.sort(key=lambda x: -x["drops"])
    h = ctx.table("herald_hexes").filter(pl.col("team_id") == team)
    points = [
        {
            "x": round(MAP_MAX - r["x"] if mirror else r["x"]),
            "y": round(MAP_MAX - r["y"] if mirror else r["y"]),
            "drops": int(r["drops"]),
        }
        for r in h.to_dicts()
    ]
    return {"drops": total, "lanes": lanes, "points": points}


def dragons_report(ctx: Context, team_id: str, side: str) -> dict[str, Any]:
    """The team's dragon-element and Herald habits, the map oriented to the side it plays."""
    ctx.check_team(team_id)
    elements = _elements(ctx, team_id)
    counted = [e for e in elements if not e["low_data"] and e["share"] is not None]
    rule = ctx.settings.dragons
    return {
        "team_id": team_id,
        "team": ctx.team_names.get(team_id, team_id),
        "side": side,
        "elements": elements,
        "fight_for": [
            e["element"]
            for e in sorted(counted, key=lambda e: -e["share"])
            if e["share"] >= rule.fight_for
        ],
        "give_up": [
            e["element"]
            for e in sorted(counted, key=lambda e: e["share"])
            if e["share"] <= rule.give_up
        ],
        "summary": _summary(ctx, team_id),
        "league": _summary(ctx, LEAGUE),
        "herald": _herald(ctx, team_id, side == "red"),
        "league_herald": _herald(ctx, LEAGUE, side == "red") | {"points": []},
    }


def top_drop(ctx: Context, team_id: str) -> dict[str, Any] | None:
    """The lane where the team releases Herald most often (lanes and river), for the plan."""
    lanes = [
        x for x in _herald(ctx, team_id, False)["lanes"] if x["lane"] != "other" and x["drops"]
    ]
    if not lanes or lanes[0]["t_p50"] is None:
        return None
    top = lanes[0]
    return {
        "lane": top["lane"],
        "t": top["t_p50"],
        "share": top["share"],
        "n": top["drops"],
        "low_data": top["low_data"],
    }
