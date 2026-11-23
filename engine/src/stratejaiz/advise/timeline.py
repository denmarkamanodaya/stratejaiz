"""`timeline_frames`: 71 frames (0:00-35:00, every 30 s) for the scrub timeline (P7,
docs/06-scrub-timeline.md). Pure over the context.

Every guidance field carries n and falls back to role-level or any-enemy data when the matchup
is thin, flagged by `scope`. Wording downstream is evidence, never orders (D-33).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.state import even_states, state_vector
from stratejaiz.planner.spikes import spike_windows
from stratejaiz.stats.inputs import phase_of

STEP_S = 30
END_S = 2100
TIMES = list(range(0, END_S + 1, STEP_S))
LOW_DATA_N = 10
INVENTORY_MIN_SHARE = 0.25
INVENTORY_TOP = 6
THREAT_HEXES = 12
JUNGLE_END_S = 900
DECISION_EVERY_S = 180
DECISION_FROM_S = 360
LANE_ROLES = {"top": "top", "mid": "mid", "bot": "bot", "support": "bot"}
PHASES = ("0-6", "6-14", "14-20", "20+")


def _by_t(frame: pl.DataFrame) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in frame.to_dicts():
        out[int(row["t"])].append(row)
    return out


def _quant(row: dict[str, Any] | None, low_n: int = LOW_DATA_N) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "p25": _r(row.get("p25")),
        "p50": _r(row.get("p50")),
        "p75": _r(row.get("p75")),
        "n": int(row["n"]),
        "low_data": int(row["n"]) < low_n,
    }


def _r(value: Any, nd: int = 1) -> float | None:
    return None if value is None else round(float(value), nd)


class _PlayerTables:
    """Per (champion, role) slices of the gold tables, indexed by clock."""

    def __init__(self, ctx: Context, champion: str, role: str, enemy: str | None) -> None:
        def sel(name: str) -> pl.DataFrame:
            return ctx.table(name).filter(pl.col("champion") == champion, pl.col("role") == role)

        self.gold = {int(r["t"]): r for r in sel("gold_curves_champion").to_dicts()}
        self.role_gold = {
            int(r["t"]): r
            for r in ctx.table("gold_curves").filter(pl.col("role") == role).to_dicts()
        }
        self.level = {int(r["t"]): r for r in sel("level_curves").to_dicts()}
        vs = ctx.table("inventory_by_minute_vs").filter(
            pl.col("champion") == champion, pl.col("role") == role, pl.col("enemy") == (enemy or "")
        )
        self.items_vs = _by_t(vs)
        self.items_any = _by_t(sel("inventory_by_minute"))
        self.timing = sel("item_timing").sort("p50").to_dicts()
        depth = sel("lane_depth_risk")
        self.safe = {r["phase"]: r for r in depth.to_dicts()}

    def inventory(self, t: int) -> dict[str, Any]:
        """Items owned by at least 25% of pro games at t: vs this enemy when that has n >= 10,
        otherwise vs any enemy (`scope` says which)."""
        rows, scope = self.items_vs.get(t, []), "vs this enemy"
        if not rows or int(rows[0]["games"]) < LOW_DATA_N:
            rows, scope = self.items_any.get(t, []), "vs any enemy"
        owned = [r for r in rows if r["share"] >= INVENTORY_MIN_SHARE][:INVENTORY_TOP]
        n = int(rows[0]["games"]) if rows else 0
        return {
            "items": [{"item": r["item"], "share": round(r["share"], 3)} for r in owned],
            "items_owned_p50": _r(rows[0]["items_owned_p50"]) if rows else None,
            "n": n,
            "low_data": n < LOW_DATA_N,
            "scope": scope,
        }

    def next_item(self, t: int) -> dict[str, Any] | None:
        for row in self.timing:
            if row["p50"] is not None and row["p50"] >= t and row["share"] >= INVENTORY_MIN_SHARE:
                return {
                    "item": row["item"],
                    "typical_s": _r(row["p50"], 0),
                    "share": round(row["share"], 3),
                    "n": int(row["n"]),
                    "low_data": int(row["n"]) < LOW_DATA_N,
                }
        return None

    def gold_at(self, t: int) -> dict[str, Any] | None:
        row = self.gold.get(t)
        scope = "champion"
        if row is None or row["n"] < LOW_DATA_N:
            row, scope = self.role_gold.get(t), "role"
        q = _quant(row)
        return {**q, "scope": scope} if q else None

    def safe_line(self, t: int) -> dict[str, Any] | None:
        row = self.safe.get(phase_name(t))
        if row is None or row.get("safe_line") is None:
            return None
        n = int(row["n_deaths"] or 0)
        return {
            "depth": round(row["safe_line"], 3),
            "n": n,
            "low_data": n < LOW_DATA_N,
            "share_of_deaths_past_line": 0.6,
        }


def phase_name(t: int) -> str:
    """Phase label for a clock (same cut points as the gold tables)."""
    return pl.select(phase_of(pl.lit(t))).item()


def _enemy_jungle(
    ctx: Context, their_team: str, jungler_id: str | None
) -> tuple[dict[int, dict], str]:
    if jungler_id:
        rows = ctx.table("jungler_location_priors").filter(pl.col("player_id") == jungler_id)
        if rows.height:
            return _zones_by_t(rows), "this jungler"
    rows = ctx.table("jungler_location_priors_team").filter(pl.col("team_id") == their_team)
    return _zones_by_t(rows), "this team's junglers"


def _zones_by_t(rows: pl.DataFrame) -> dict[int, dict]:
    out = {}
    for t, group in _by_t(rows).items():
        group.sort(key=lambda r: r["p"], reverse=True)
        n = int(group[0]["n_t"])
        out[t] = {
            "zones": [{"zone": r["zone_rel"], "p": round(r["p"], 3)} for r in group[:5]],
            "n": n,
            "low_data": n < LOW_DATA_N,
        }
    return out


def _gank_risk(ctx: Context, their_team: str) -> dict[tuple[str, int], dict]:
    rows = ctx.table("gank_windows").filter(pl.col("team_id") == their_team)
    return {
        (r["lane"], int(r["t"])): {
            "p": round(r["p_gank"], 3),
            "n": int(r["games"]),
            "low_data": bool(r["low_data"]),
        }
        for r in rows.to_dicts()
    }


def _threat_zones(ctx: Context, theirs: list[dict[str, str]]) -> dict[str, list[dict]]:
    keys = pl.DataFrame(
        {"champion": [p["champion"] for p in theirs], "role": [p["role"] for p in theirs]}
    )
    kills = (
        ctx.table("heatmaps").filter(pl.col("kind") == "kill").join(keys, on=["champion", "role"])
    )
    out = {}
    for phase in PHASES:
        hexes = (
            kills.filter(pl.col("phase") == phase)
            .group_by("q", "r", "x", "y")
            .agg(pl.col("n").sum())
        )
        total = int(hexes["n"].sum()) if hexes.height else 0
        top = hexes.sort("n", descending=True).head(THREAT_HEXES).to_dicts()
        out[phase] = [
            {
                "x": round(h["x"]),
                "y": round(h["y"]),
                "n": int(h["n"]),
                "share": round(h["n"] / total, 3) if total else 0.0,
            }
            for h in top
        ]
    return out


def _objective_markers(ctx: Context, their_team: str) -> list[dict[str, Any]]:
    w = ctx.table("objective_windows")
    out = []
    for r in w.filter(pl.col("team_id") == "*").to_dicts():
        team = w.filter(pl.col("team_id") == their_team, pl.col("objective") == r["objective"])
        trow = team.row(0, named=True) if team.height else None
        out.append(
            {
                "objective": r["objective"],
                "earliest_s": r["earliest_s"],
                "typical_s": _r(r["p50"], 0),
                "n": int(r["n"]),
                "their_first_take_s": _r(trow["p50"], 0) if trow else None,
                "their_first_rate": _r(trow["first_rate"], 3) if trow else None,
                "their_n": int(trow["n"]) if trow else 0,
            }
        )
    return out


def _enemy_expectations(
    ctx: Context, theirs: list[dict[str, str]], roster: dict[str, str]
) -> list[dict]:
    out = []
    ult = ctx.table("ult_usage")
    dossiers = ctx.table("player_dossiers")
    for p in theirs:
        u = ult.filter(pl.col("champion") == p["champion"])
        pid = p.get("player_id") or roster.get(p["role"])
        d = dossiers.filter(pl.col("player_id") == pid) if pid else dossiers.head(0)
        drow = d.row(0, named=True) if d.height else None
        out.append(
            {
                "role": p["role"],
                "champion": p["champion"],
                "player_id": pid,
                "first_r_s": _r(u["first_r_p50"][0], 0) if u.height else None,
                "r_n": int(u["n"][0]) if u.height else 0,
                "first_roam_s": _r(drow["first_roam_p50"], 0) if drow else None,
                "early_kills_per_game": _r(drow["early_kills_per_game"], 2) if drow else None,
                "player_n": int(drow["n"]) if drow else 0,
            }
        )
    return out


def _wp_curve(
    ctx: Context, side: str, override_t: int | None, overrides: dict[str, float] | None
) -> list[dict]:
    """Even-game M1 per frame; from an override onward, how the 50 most similar pro states went
    (their M1 at the same time offset, or their result if the game had ended)."""
    eng = ctx.engine
    wp = eng.m1.predict(even_states(TIMES, side))
    curve = [
        {"t": t, "p": round(float(p), 4), "basis": "even game", "n": None}
        for t, p in zip(TIMES, wp, strict=True)
    ]
    if override_t is None:
        return curve
    rows, _ = eng.index.query(state_vector(override_t, side, overrides), override_t, k=50)
    index = _frame_index(ctx)
    for point in curve:
        if point["t"] < override_t:
            continue
        ahead = point["t"] - override_t
        vals = []
        for r in rows:
            later = index.get((eng.game[r], eng.team[r], int(eng.t[r]) + ahead))
            vals.append(float(eng.wp[later]) if later is not None else float(eng.label[r]))
        point.update(p=round(float(np.mean(vals)), 4), basis="similar pro games", n=len(vals))
    return curve


def _frame_index(ctx: Context) -> dict[tuple[str, str, int], int]:
    """(game, team, t) -> row, built once per context."""
    if "frame_index" not in ctx.cache:
        eng = ctx.engine
        rows = zip(eng.game, eng.team, eng.t, strict=True)
        ctx.cache["frame_index"] = {(g, tm, int(t)): i for i, (g, tm, t) in enumerate(rows)}
    return ctx.cache["frame_index"]


def timeline_frames(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    side: str,
    override_t: int | None = None,
    overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """All frames plus the event track (spikes, objectives), threat zones and decision points."""
    enemy_by_role = {p["role"]: p["champion"] for p in theirs}
    roster = {
        r["role"]: r["player_id"]
        for r in ctx.table("rosters").filter(pl.col("team_id") == their_team).to_dicts()
    }
    tables = {
        p["role"]: _PlayerTables(ctx, p["champion"], p["role"], enemy_by_role.get(p["role"]))
        for p in ours
    }
    their_tables = {p["role"]: _PlayerTables(ctx, p["champion"], p["role"], None) for p in theirs}
    jungle, jungle_scope = _enemy_jungle(
        ctx,
        their_team,
        next((p.get("player_id") for p in theirs if p["role"] == "jungle"), None)
        or roster.get("jungle"),
    )
    ganks = _gank_risk(ctx, their_team)
    wp = _wp_curve(ctx, side, override_t, overrides)
    frames = []
    for i, t in enumerate(TIMES):
        our_cards = []
        for p in ours:
            tb = tables[p["role"]]
            lane = LANE_ROLES.get(p["role"])
            our_cards.append(
                {
                    "role": p["role"],
                    "champion": p["champion"],
                    "gold": tb.gold_at(t),
                    "level": _quant(tb.level.get(t)),
                    "inventory": tb.inventory(t),
                    "next_item": tb.next_item(t),
                    "safe_line": tb.safe_line(t) if lane else None,
                    "gank_risk": ganks.get((lane, t)) if lane and t <= JUNGLE_END_S else None,
                }
            )
        their_cards = [
            {
                "role": p["role"],
                "champion": p["champion"],
                "gold": their_tables[p["role"]].gold_at(t),
                "level": _quant(their_tables[p["role"]].level.get(t)),
            }
            for p in theirs
        ]
        frames.append(
            {
                "t": t,
                "phase": phase_name(t),
                "wp": wp[i],
                "ours": our_cards,
                "theirs": their_cards,
                "enemy_jungler": ({**jungle[t], "scope": jungle_scope} if t in jungle else None),
            }
        )
    spikes = spike_windows(
        [(p["champion"], p["role"]) for p in ours],
        [(p["champion"], p["role"]) for p in theirs],
        ctx.table("power_spikes"),
        ctx.engine.gold["spike_bumps"],
    )
    objectives = _objective_markers(ctx, their_team)
    decisions = sorted(
        {
            *range(DECISION_FROM_S, END_S + 1, DECISION_EVERY_S),
            *[int(o["earliest_s"]) for o in objectives if o["earliest_s"]],
        }
    )
    return {
        "our_team": our_team,
        "their_team": their_team,
        "side": side,
        "step_s": STEP_S,
        "frames": frames,
        "spikes": spikes,
        "objectives": objectives,
        "threat_zones": _threat_zones(ctx, theirs),
        "enemy_expectations": _enemy_expectations(ctx, theirs, roster),
        "decision_points": decisions,
        "notes": [
            "Positions come from events (kills, level-ups, objectives), not continuous tracking.",
            "Values describe what pro teams did and how often it worked; not a guarantee.",
        ],
    }
