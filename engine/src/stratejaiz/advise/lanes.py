"""Lane advice: lane-by-lane matchups and counter picks (P7). Pure over the context.

M2 is served for lane win probability (D-77). It is fitted from the blue side's view, so a red
lane is scored as 1 - P(enemy wins as blue). The P4 matchup table supplies n, the 80% interval,
GD15 and lane kill rates. Every value carries n; n < 10 is flagged `low_data`.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context

LOW_DATA_N = 10
MIN_ROLE_GAMES = 5  # a champion must have this many games in the role to be suggested


def lane_win(ctx: Context, role: str, ours: str, theirs: str, side: str) -> float:
    """P(our laner's team wins) from M2, for our side of the map."""
    if side == "blue":
        frame = pl.DataFrame({"role": [role], "champion": [ours], "enemy": [theirs]})
        return float(ctx.m2.predict_win(frame)[0])
    frame = pl.DataFrame({"role": [role], "champion": [theirs], "enemy": [ours]})
    return 1.0 - float(ctx.m2.predict_win(frame)[0])


def _matchup_row(ctx: Context, role: str, ours: str, theirs: str) -> dict[str, Any] | None:
    m = ctx.table("matchups").filter(
        pl.col("role") == role, pl.col("champion") == ours, pl.col("enemy") == theirs
    )
    return m.row(0, named=True) if m.height else None


def lane_report(ctx: Context, role: str, ours: str, theirs: str, side: str) -> dict[str, Any]:
    """One lane: M2 win probability plus the table's n, interval and laning numbers."""
    row = _matchup_row(ctx, role, ours, theirs)
    n = int(row["n"]) if row else 0
    return {
        "role": role,
        "ours": ours,
        "theirs": theirs,
        "p_win": round(lane_win(ctx, role, ours, theirs, side), 4),
        "n": n,
        "low_data": n < LOW_DATA_N,
        "ci80": [round(row["ci80_low"], 4), round(row["ci80_high"], 4)] if row else None,
        "gd15": round(row["gd15"], 1) if row and row["gd15"] is not None else None,
        "lane_kill_rate": round(row["lane_kill_rate"], 3) if row else None,
        "lane_death_rate": round(row["lane_death_rate"], 3) if row else None,
        "source": "M2 lane model + P4 matchup table"
        if row
        else "M2 lane model (no pro games of this pair)",
    }


def counter_picks(
    ctx: Context,
    role: str,
    enemy: str,
    locked: list[str],
    pool: list[str] | None,
    side: str = "blue",
    top: int = 10,
) -> list[dict[str, Any]]:
    """Ranked counters for `role` vs `enemy`, excluding Fearless-locked champions (D-16).

    Candidates: champions with at least 5 games in the role (or the given pool). Score = M2 win
    probability for our side; each row adds n, the 80% interval, GD15 and the top core items.
    """
    base = ctx.table("champ_role_baseline").filter(
        pl.col("role") == role, pl.col("n") >= MIN_ROLE_GAMES
    )
    names = base["champion"].to_list()
    if pool:
        names = [c for c in names if c in set(pool)]
    blocked = set(locked) | {enemy}
    rows = []
    for champ in names:
        if champ in blocked:
            continue
        report = lane_report(ctx, role, champ, enemy, side)
        paths = ctx.table("build_paths").filter(
            pl.col("champion") == champ, pl.col("role") == role, pl.col("rank") == 1
        )
        report["core_path"] = paths["path"][0] if paths.height else None
        report["champion"] = champ
        rows.append(report)
    rows.sort(
        key=lambda r: (r["low_data"], -r["p_win"])
    )  # supported counters first, low data after
    return rows[:top]


def strong_into(
    ctx: Context, role: str, champion: str, side: str = "blue", top: int = 10
) -> list[dict[str, Any]]:
    """The lane opponents `champion` does best against in `role` (counter_picks read the other way).

    Candidates: champions with at least 5 games in the role. Each row is `champion`'s lane report
    vs that opponent (`champion` field = the opponent); supported pairs first, low data after.
    """
    base = ctx.table("champ_role_baseline").filter(
        pl.col("role") == role, pl.col("n") >= MIN_ROLE_GAMES
    )
    rows = []
    for enemy in base["champion"].to_list():
        if enemy == champion:
            continue
        report = lane_report(ctx, role, champion, enemy, side)
        report["champion"] = enemy
        report["core_path"] = None
        rows.append(report)
    rows.sort(key=lambda r: (r["low_data"], -r["p_win"]))
    return rows[:top]
