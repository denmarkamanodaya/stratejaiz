"""Baron and teamfights report for one team (D-117, docs/design/baron-fights-mock.html). Pure.

Baron buff window (what the team takes in 3 minutes, and what it gives up when the other team has
Baron), first Baron, teamfights by phase (won share of decided fights), what follows a won fight
and an ace, where fights happen and late death timers, each against the league, with n.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.stats.maps import mirror_to_blue
from stratejaiz.stats.vision import LEAGUE

LOW_DATA_N = 10
PHASES = ("laning", "mid", "late")
NEXT = ("tower", "dragon", "baron", "inhibitor", "reset")


def _rate(a: float, b: float, nd: int = 4) -> float | None:
    return round(a / b, nd) if b else None


def _window(ctx: Context, team: str, role: str) -> dict[str, Any] | None:
    c = ctx.table("baron_conversion").filter(pl.col("team_id") == team, pl.col("role") == role)
    if not c.height:
        return None
    r = c.row(0, named=True)
    n = int(r["barons"])
    return {
        "barons": n,
        "towers": _rate(r["towers"], n, 2),
        "inhibitors": _rate(r["inhibitors"], n, 2),
        "kills": _rate(r["kills"], n, 2),
        "kills_back": _rate(r["kills_back"], n, 2),
        "ended_share": _rate(r["ended"], n),
        "swing": round(r["swing_sum"] / r["swing_n"]) if r["swing_n"] else None,
        "swing_n": int(r["swing_n"]),
        "low_data": n < LOW_DATA_N,
    }


def _first(ctx: Context, team: str) -> dict[str, Any] | None:
    f = ctx.table("baron_first").filter(pl.col("team_id") == team)
    if not f.height:
        return None
    r = f.row(0, named=True)
    return {
        "games": int(r["games"]),
        "took_first_share": _rate(r["took_first"], r["games"]),
        "first_s_p50": None if r["first_s_p50"] is None else round(r["first_s_p50"]),
        "low_data": int(r["games"]) < LOW_DATA_N,
    }


def _games(ctx: Context, team: str) -> int:
    """All games the team played (the wards table keeps the per-team game count, D-115)."""
    g = ctx.table("ward_summary").filter(pl.col("team_id") == team)
    return int(g["games"][0]) if g.height else 0


def _phases(ctx: Context, team: str) -> list[dict[str, Any]]:
    f = ctx.table("fight_phases")
    games = _games(ctx, team)
    d = ctx.table("death_timers")
    out = []
    for phase in PHASES:
        row = f.filter(pl.col("team_id") == team, pl.col("phase") == phase)
        lg = f.filter(pl.col("team_id") == LEAGUE, pl.col("phase") == phase)
        dt = d.filter(pl.col("team_id") == team, pl.col("phase") == phase)
        dl = d.filter(pl.col("team_id") == LEAGUE, pl.col("phase") == phase)
        r = (
            row.row(0, named=True)
            if row.height
            else {"fights": 0, "wins": 0, "losses": 0, "games": 0}
        )
        lr = lg.row(0, named=True) if lg.height else {"wins": 0, "losses": 0}
        decided = r["wins"] + r["losses"]
        out.append(
            {
                "phase": phase,
                "fights": int(r["fights"]),
                "wins": int(r["wins"]),
                "losses": int(r["losses"]),
                "win_share": _rate(r["wins"], decided),
                "league_win_share": _rate(lr["wins"], lr["wins"] + lr["losses"]),
                "games": games,
                "per_game": _rate(r["fights"], games, 2),
                "dead_s": round(dt["dead_mean"][0], 1) if dt.height else None,
                "league_dead_s": round(dl["dead_mean"][0], 1) if dl.height else None,
                "deaths": int(dt["deaths"][0]) if dt.height else 0,
                "low_data": decided < LOW_DATA_N,
            }
        )
    return out


def _follow(ctx: Context, team: str, kind: str) -> dict[str, Any]:
    f = ctx.table("fight_follow").filter(pl.col("team_id") == team, pl.col("kind") == kind)
    counts = {r["next"]: int(r["n"]) for r in f.to_dicts()}
    total = sum(counts.values())
    return {
        "n": total,
        "low_data": total < LOW_DATA_N,
        "next": [
            {"next": k, "share": _rate(counts.get(k, 0), total), "n": counts.get(k, 0)}
            for k in NEXT
        ],
    }


def fights_report(ctx: Context, team_id: str, side: str) -> dict[str, Any]:
    """The team's Baron conversion and teamfight habits, map oriented to the side it plays."""
    ctx.check_team(team_id)
    mirror = side == "red"
    hexes = []
    for r in ctx.table("fight_hexes").filter(pl.col("team_id") == team_id).to_dicts():
        # Stored in the team's view; the same lane-keeping mirror turns it back to red (H7).
        x, y = mirror_to_blue(r["x"], r["y"]) if mirror else (r["x"], r["y"])
        hexes.append(
            {"x": round(x), "y": round(y), "fights": int(r["fights"]), "wins": int(r["wins"])}
        )
    return {
        "team_id": team_id,
        "team": ctx.team_names.get(team_id, team_id),
        "side": side,
        "took": _window(ctx, team_id, "took"),
        "gave": _window(ctx, team_id, "gave"),
        "league": _window(ctx, LEAGUE, "took"),
        "first": _first(ctx, team_id),
        "league_first": _first(ctx, LEAGUE),
        "phases": _phases(ctx, team_id),
        "after_win": _follow(ctx, team_id, "any"),
        "after_ace": _follow(ctx, team_id, "ace"),
        "league_after_win": _follow(ctx, LEAGUE, "any"),
        "hexes": hexes,
    }


def plan_facts(ctx: Context, team_id: str) -> dict[str, Any]:
    """Their first Baron, Baron conversion and what follows their won fights, for the plan."""
    return {
        "first": _first(ctx, team_id),
        "took": _window(ctx, team_id, "took"),
        "after_win": _follow(ctx, team_id, "any"),
        "after_ace": _follow(ctx, team_id, "ace"),
    }
