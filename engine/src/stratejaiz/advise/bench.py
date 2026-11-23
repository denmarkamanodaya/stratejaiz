"""Player duels for one matchup (D-119, docs/design/player-benchmarks-mock.html). Pure.

Each role's two players (from the rosters) against the role average: CS, gold, total damage and
vision per minute, kill participation and deaths per game, over all their games or only on the
champion they play here (then against the role average on that champion). Standouts are the
biggest gaps from the role average with 10+ games. Every number carries n.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, Context
from stratejaiz.advise.scout import roster

LOW_DATA_N = 10
STANDOUT = 0.10  # 10% from the role average
METRICS = ("cs", "gold", "damage", "vision", "kp", "deaths")
LOWER_BETTER = {"deaths"}


def _rates(r: dict[str, Any]) -> dict[str, float | None]:
    m = r["minutes"] or 0
    return {
        "cs": round(r["cs"] / m, 2) if m else None,
        "gold": round(r["gold"] / m, 1) if m else None,
        "damage": round(r["damage"] / m, 1) if m else None,
        "vision": round(r["vision"] / m, 3) if m else None,
        "kp": round(r["kp_num"] / r["team_kills"], 4) if r["team_kills"] else None,
        "deaths": round(r["deaths"] / r["games"], 2) if r["games"] else None,
    }


def _row(b: pl.DataFrame, player: str, role: str, champion: str) -> dict[str, Any] | None:
    x = b.filter(
        pl.col("player_id") == player, pl.col("role") == role, pl.col("champion") == champion
    )
    return x.row(0, named=True) if x.height else None


def _side(
    ctx: Context, b: pl.DataFrame, pick: dict[str, Any] | None, role: str, champion: str, scope: str
):
    if not pick:
        return None
    champ = champion if scope == "champion" else "*"
    mine = _row(b, pick["player_id"], role, champ)
    avg = _row(b, "*", role, champ)
    rates = _rates(mine) if mine else dict.fromkeys(METRICS)
    base = _rates(avg) if avg else dict.fromkeys(METRICS)
    games = int(mine["games"]) if mine else 0
    metrics = []
    for k in METRICS:
        v, a = rates[k], base[k]
        rel = round((v - a) / a, 4) if v is not None and a else None
        metrics.append(
            {
                "metric": k,
                "value": v,
                "role_avg": a,
                "rel": rel,
                "better": None if rel is None else (rel <= 0 if k in LOWER_BETTER else rel >= 0),
            }
        )
    return {
        "player_id": pick["player_id"],
        "player": pick.get("player_name") or pick["player_id"],
        "champion": champion,
        "games": games,
        "role_games": int(avg["games"]) if avg else 0,
        "low_data": games < LOW_DATA_N,
        "metrics": metrics,
    }


def _standouts(duels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Their two biggest gaps from the role average, and our best edge (10+ games, 10%+)."""
    found = []
    for d in duels:
        for team in ("theirs", "ours"):
            side = d[team]
            if not side or side["low_data"]:
                continue
            for m in side["metrics"]:
                if m["rel"] is not None and abs(m["rel"]) >= STANDOUT:
                    found.append(
                        {
                            "team": team,
                            "role": d["role"],
                            "player": side["player"],
                            "champion": side["champion"],
                            "games": side["games"],
                            **m,
                        }
                    )
    theirs = sorted((f for f in found if f["team"] == "theirs"), key=lambda f: -abs(f["rel"]))[:2]
    ours = sorted(
        (f for f in found if f["team"] == "ours" and f["better"]), key=lambda f: -abs(f["rel"])
    )[:1]
    return theirs + ours


def player_duels(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    scope: str = "all",
) -> dict[str, Any]:
    """Each role's duel: our player and theirs against the role average."""
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    b = ctx.table("player_bench")
    ro, rt = roster(ctx, our_team), roster(ctx, their_team)
    champ_o = {p["role"]: p["champion"] for p in ours}
    champ_t = {p["role"]: p["champion"] for p in theirs}
    duels = [
        {
            "role": role,
            "ours": _side(ctx, b, ro.get(role), role, champ_o.get(role, ""), scope),
            "theirs": _side(ctx, b, rt.get(role), role, champ_t.get(role, ""), scope),
        }
        for role in ROLES
    ]
    return {"scope": scope, "duels": duels, "standouts": _standouts(duels)}
