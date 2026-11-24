"""Team scorecard (D-126, docs/design/match-v2-mock.html). Pure over the context.

One overall number for a team's form, built from five areas the gold tables already hold. Each
area is a percentile against every team with at least LOW_DATA_N games in the data:

    early game     gold difference at 15:00 (team_identity.gd15)
    objectives     share of games they took the first dragon and the first Baron (mean of both)
    teamfights     share of decided fights won (fight_phases, all phases)
    vision         wards placed per game (ward_summary, all phases)
    draft comfort  picks-weighted edge of their champions over other teams' record on them

percentile = share of qualifying teams below the value, ties counted half (so 50 = middle).
             Rate areas (objectives, teamfights) are shrunk toward the league first (D-136).
overall    = mean of the available area percentiles. It describes how they have played (form),
             not a prediction. Every area carries its n; under LOW_DATA_N is flagged, never hidden.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.certainty import eb_strength, shrink
from stratejaiz.advise.context import Context
from stratejaiz.advise.team_champions import team_records

LOW_DATA_N = 10

AREAS = (
    ("early", "Early game"),
    ("objectives", "Objectives"),
    ("teamfights", "Teamfights"),
    ("vision", "Vision"),
    ("comfort", "Draft comfort"),
)
METHOD = {
    "early": "Average gold difference at 15:00 across their games.",
    "objectives": "Mean of the share of games they took the first dragon and the first Baron.",
    "teamfights": "Share of decided teamfights won (3+ kills chained within 15 s).",
    "vision": "Wards placed per game, all game phases.",
    "comfort": "Their record on each champion against other teams' record on it, weighted by "
    "how often they pick it, in percentage points.",
}


def _early(ctx: Context) -> pl.DataFrame:
    t = ctx.table("team_identity")
    return t.select("team_id", pl.col("gd15").alias("value"), pl.col("n").cast(pl.Int64))


def _objectives(ctx: Context) -> pl.DataFrame:
    d = ctx.table("drake_summary").select(
        "team_id", (pl.col("first_taken") / pl.col("games")).alias("drake"), pl.col("games")
    )
    b = ctx.table("baron_first").select(
        "team_id", (pl.col("took_first") / pl.col("games")).alias("baron")
    )
    j = d.join(b, on="team_id", how="inner")
    return j.select(
        "team_id",
        ((pl.col("drake") + pl.col("baron")) / 2).alias("value"),
        pl.col("games").cast(pl.Int64).alias("n"),
    )


def _teamfights(ctx: Context) -> pl.DataFrame:
    f = ctx.table("fight_phases").group_by("team_id").agg(pl.col("wins", "losses").sum())
    decided = pl.col("wins") + pl.col("losses")
    return f.filter(decided > 0).select(
        "team_id", (pl.col("wins") / decided).alias("value"), decided.cast(pl.Int64).alias("n")
    )


def _vision(ctx: Context) -> pl.DataFrame:
    w = ctx.table("ward_summary")
    games = w.group_by("team_id").agg(pl.col("games").max())  # same games in every phase row
    wards = w.group_by("team_id").agg(pl.col("wards").sum())
    j = wards.join(games, on="team_id").filter(pl.col("games") > 0)
    return j.select(
        "team_id",
        (pl.col("wards") / pl.col("games")).alias("value"),
        pl.col("games").cast(pl.Int64).alias("n"),
    )


def _comfort(ctx: Context) -> pl.DataFrame:
    r = team_records(ctx).filter(pl.col("edge").is_not_null(), pl.col("picks") > 0)
    return r.group_by("team_id").agg(
        ((pl.col("edge") * pl.col("picks")).sum() / pl.col("picks").sum()).alias("value"),
        pl.col("picks").sum().cast(pl.Int64).alias("n"),
    )


def percentile(value: float, others: list[float]) -> float:
    """Share of `others` below `value`, ties counted half; 0.5 when there is nothing to compare."""
    if not others:
        return 0.5
    below = sum(1 for o in others if o < value)
    ties = sum(1 for o in others if o == value)
    return (below + 0.5 * ties) / len(others)


def _show(area: str, v: float) -> str:
    if area == "early":
        return f"{'+' if v >= 0 else '-'}{abs(round(v)):,} gold at 15:00"
    if area == "vision":
        return f"{v:.1f} wards per game"
    if area == "comfort":
        return f"{'+' if v >= 0 else '-'}{abs(round(v * 100))} pts on their picks"
    return f"{round(v * 100)}%"


SHAPE_MINUTES = (10, 15, 20, 25)
RATE_AREAS = {"objectives", "teamfights"}  # shares out of n games or fights (shrunk before ranking)


def _shape(ctx: Context, team_id: str) -> dict[str, Any]:
    """Game shape (D-135): the team's average gold lead at 10, 15, 20 and 25 minutes."""
    row = ctx.table("team_identity").filter(pl.col("team_id") == team_id)
    if not row.height:
        return {"shape": [], "shape_n": 0}
    r = row.row(0, named=True)
    points = [
        {"minute": m, "gold_diff": round(float(r[f"gd{m}"]), 1)}
        for m in SHAPE_MINUTES
        if r.get(f"gd{m}") is not None
    ]
    return {"shape": points, "shape_n": int(r["n"])}


def scorecard(ctx: Context, team_id: str) -> dict[str, Any]:
    """The team's five area percentiles and their mean (all patches)."""
    ctx.check_team(team_id)
    frames = {
        "early": _early(ctx),
        "objectives": _objectives(ctx),
        "teamfights": _teamfights(ctx),
        "vision": _vision(ctx),
        "comfort": _comfort(ctx),
    }
    areas = []
    for key, label in AREAS:
        f = frames[key].filter(pl.col("value").is_not_null())
        mine = f.filter(pl.col("team_id") == team_id)
        if not mine.height:
            areas.append(
                {
                    "key": key,
                    "label": label,
                    "value": None,
                    "display": "no data",
                    "league": None,
                    "percentile": None,
                    "n": 0,
                    "low_data": True,
                    "method": METHOD[key],
                }
            )
            continue
        value, n = float(mine["value"][0]), int(mine["n"][0])
        pool = f.filter(pl.col("n") >= LOW_DATA_N, pl.col("team_id") != team_id)
        others = pool["value"].to_list()
        league = float(pool["value"].mean()) if pool.height else None
        mine_rank, method = value, METHOD[key]
        if key in RATE_AREAS and pool.height >= 3:
            # A4: rates are pulled toward the league by an empirical-Bayes K before ranking, so a
            # short lucky run does not top the table (the shown value stays the raw rate).
            qual = f.filter(pl.col("n") >= LOW_DATA_N)
            k = eb_strength((qual["value"] * qual["n"]).to_list(), qual["n"].to_list())
            mean = float(qual["value"].mean())
            mine_rank = shrink(value * n, n, mean, k)
            others = [
                shrink(v * g, g, mean, k) for v, g in zip(others, pool["n"].to_list(), strict=True)
            ]
            method = f"{method} Ranked after pulling each team toward the league by {k:.0f} games."
        areas.append(
            {
                "key": key,
                "label": label,
                "value": round(value, 4),
                "display": _show(key, value),
                "league": None if league is None else round(league, 4),
                "league_display": None if league is None else _show(key, league),
                "percentile": round(percentile(mine_rank, others) * 100),
                "n": n,
                "low_data": n < LOW_DATA_N,
                "teams": len(others),
                "method": method,
            }
        )
    scored = [a["percentile"] for a in areas if a["percentile"] is not None]
    t = ctx.table("teams").filter(pl.col("team_id") == team_id)
    games = int(t["games"][0]) if t.height else 0
    return {
        "team_id": team_id,
        "team": ctx.team_names.get(team_id, team_id),
        "games": games,
        **_shape(ctx, team_id),
        "overall": round(sum(scored) / len(scored)) if scored else None,
        "areas": areas,
        "low_data": games < LOW_DATA_N,
    }
