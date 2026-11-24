"""Planner-backed advice: decision options, state advice and the game-plan timeline (P7). Pure.

Lines and options are ranked choices with value, n and fallback flags (D-33, D-83): they describe
what pro teams in similar states did and how it went, never what a player must do.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.state import state_vector
from stratejaiz.planner.options import root_options
from stratejaiz.planner.search import Line, plan, reply_outcomes

K_SIMILAR = 50
CAVEAT = "Pros who took this in similar states; objective moves assume the take succeeded."
PHASE_ENDS = {"0-6": 360, "6-14": 840, "14-20": 1200, "20+": 1800}
ROLES = ("top", "jungle", "mid", "bot", "support")


def _line(line: Line) -> dict[str, Any]:
    return {
        "value": round(line.value, 4),
        "steps": [
            {
                "t": s.t,
                "action": s.action,
                "wp_after": round(s.value, 4),
                "dwp": round(s.dwp, 4),
                "n": s.n_min,
                "replies": s.replies,
            }
            for s in line.steps
        ],
    }


# What "it fails" means for a move, as a state change the win model can score (D-140). Moves
# without a clear failure state get none (the web says so instead of guessing).
FAIL_STATES = {
    "dragon": ("They take the dragon instead", {"dragons_enemy": 1}),
    "baron": ("They take Baron instead", {"baron_enemy": 1}),
    "skirmish": ("We lose the skirmish (a kill behind)", {"kills_diff": -1}),
}


def _fail(
    ctx: Context, action: str, t: int, side: str, overrides: dict[str, float] | None
) -> dict[str, Any] | None:
    spec = FAIL_STATES.get(action)
    if spec is None:
        return None
    label, change = spec
    base = dict(overrides or {})
    merged = {k: base.get(k, 0.0) + v for k, v in change.items()}
    wp = float(ctx.engine.m1.predict(state_vector(t, side, {**base, **merged}).reshape(1, -1))[0])
    return {"label": label, "wp": round(wp, 4)}


def options_at(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    t: int,
    overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Planner line, alternatives, per-reply branches and DR-ranked options at clock t (cached)."""
    key = ("options", our_team, their_team, side, t, tuple(sorted((overrides or {}).items())))
    if key in ctx.cache:
        return ctx.cache[key]
    state = state_vector(t, side, overrides)
    p = plan(ctx.engine, state, their_team)
    opts = root_options(ctx.engine, state, our_team)
    replies = reply_outcomes(ctx.engine, state, their_team)
    out = {
        "t": t,
        "start_wp": round(p.start_wp, 4),
        "line": _line(p.principal),
        "alternatives": [_line(a) for a in p.alternatives],
        "branches": {reply: _line(line) for reply, line in p.branches.items()},
        "options": [
            {
                "action": o.action,
                "wp_after": round(o.value, 4),
                "dwp": round(o.dwp, 4),
                "ci90": [round(o.ci90[0], 4), round(o.ci90[1], 4)],
                "n": o.n,
                "share_of_similar_teams": round(o.propensity, 3),
                # How far the matched pro states sit from this one (audit H8, D-156).
                "neighbour_distance": None
                if o.neighbour_distance is None
                else round(o.neighbour_distance, 3),
                "replies": replies.get(o.action, []),
                "fail": _fail(ctx, o.action, t, side, overrides),
            }
            for o in opts
        ],
        "pruned": p.pruned,
        "caveat": CAVEAT,
    }
    ctx.cache[key] = out
    return out


def state_advice(
    ctx: Context, our_team: str, their_team: str, side: str, t: int, overrides: dict[str, float]
) -> dict[str, Any]:
    """Similar pro states (M3) with how they ended, plus the options at this state."""
    eng = ctx.engine
    state = state_vector(t, side, overrides)
    rows, dist = eng.index.query(state, t, k=K_SIMILAR)
    return {
        "t": t,
        "wp": round(float(eng.m1.predict(state.reshape(1, -1))[0]), 4),
        "similar": {
            "n": len(rows),
            "won_share": round(float(eng.label[rows].mean()), 3) if len(rows) else None,
            "mean_distance": round(float(np.mean(dist)), 3) if len(rows) else None,
        },
        "options": options_at(ctx, our_team, their_team, side, t, overrides),
    }


def game_plan_timeline(
    ctx: Context, our_team: str, their_team: str, ours: list[dict[str, str]], side: str
) -> dict[str, Any]:
    """Phase windows with gold targets, objective timings, their habits and trigger branches."""
    gold = ctx.table("gold_curves_champion")
    windows = ctx.table("objective_windows")
    theirs = windows.filter(pl.col("team_id") == their_team)
    phases = []
    for phase, end in PHASE_ENDS.items():
        targets = []
        for p in ours:
            row = gold.filter(
                pl.col("champion") == p["champion"], pl.col("role") == p["role"], pl.col("t") == end
            )
            if row.height:
                targets.append(
                    {
                        "role": p["role"],
                        "champion": p["champion"],
                        "gold_p50": round(row["p50"][0]),
                        "n": int(row["n"][0]),
                        "low_data": bool(row["low_data"][0]),
                    }
                )
        objectives = [
            {
                "objective": r["objective"],
                "typical_s": round(r["p50"]),
                "n": int(r["n"]),
                "their_first_rate": None if r["first_rate"] is None else round(r["first_rate"], 3),
            }
            for r in theirs.to_dicts()
            if r["p50"] is not None and r["p50"] <= end
        ]
        phases.append(
            {
                "phase": phase,
                "until_s": end,
                "gold_targets": targets,
                "their_objectives": objectives,
            }
        )
    return {"phases": phases, "branches": ctx.triggers.to_dicts()}
