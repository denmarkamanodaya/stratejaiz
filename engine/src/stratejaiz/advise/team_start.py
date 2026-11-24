"""Team-strength start for the draft chance (D-144). Pure over the context.

Before any lane counts, the draft chance used to be the side's start only (M1 for an even game:
blue 52.5%), so T1 vs Cloud9 Kia and Cloud9 Kia vs T1 showed the same number. The start now adds
both teams' own records on the sides they play here, on the log-odds scale:

    logit(start) = logit(side_wp)
                 + [logit(ours on our side)   - logit(league on that side)]
                 + [logit(1 - theirs on their side) - logit(1 - league on their side)]

Each team rate is pulled toward the league rate for that side by an empirical-Bayes K (method of
moments over every team's side record, `certainty.eb_strength`), so a few games move it little.
All patches, from the gold `org_matchups` table; n = the team's games on that side.
"""

from __future__ import annotations

import math
from typing import Any

import polars as pl

from stratejaiz.advise.certainty import eb_strength, shrink
from stratejaiz.advise.context import Context, cache_key, memo
from stratejaiz.advise.state import start_wp

LOW_DATA_N = 10


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _side_records(ctx: Context) -> dict[str, Any]:
    """Per side: every team's wins and games, the league rate, and the fitted K."""

    def build() -> dict[str, Any]:
        rows = (
            ctx.table("org_matchups")
            .group_by("team_id", "side")
            .agg(pl.col("games").sum(), pl.col("wins").sum())
        )
        out: dict[str, Any] = {}
        for side in ("blue", "red"):
            r = rows.filter(pl.col("side") == side)
            games, wins = r["games"].to_list(), r["wins"].to_list()
            out[side] = {
                "teams": {
                    t: (int(w), int(g)) for t, w, g in zip(r["team_id"], wins, games, strict=True)
                },
                "league": sum(wins) / sum(games) if sum(games) else 0.5,
                "league_wins": int(sum(wins)),
                "league_games": int(sum(games)),
                "k": eb_strength(wins, games),
            }
        return out

    return memo(ctx, cache_key("side_records"), build)


def _part(rec: dict[str, Any], team: str, name: str, side: str) -> dict[str, Any]:
    wins, games = rec["teams"].get(team, (0, 0))
    rate = shrink(wins, games, rec["league"], rec["k"])
    return {
        "team": name,
        "side": side,
        "wins": wins,
        "games": games,
        "rate": round(rate, 4),
        "raw": round(wins / games, 4) if games else None,
        "league": round(rec["league"], 4),
        "league_wins": rec["league_wins"],
        "league_games": rec["league_games"],
        "k": round(rec["k"], 1),
        "low_data": games < LOW_DATA_N,
    }


def coverage(ctx: Context, our_team: str, their_team: str) -> dict[str, Any]:
    """What links the two teams' records (D-147): opponents both have played, and their games
    against each other. With fewer than the Settings' shared-opponent minimum (default 2) and no
    head-to-head, their win rates come from separate fields (different leagues) and are not
    compared. Settings can also turn team records off entirely (D-152)."""
    rule = ctx.settings.draft
    m = ctx.table("org_matchups").group_by("team_id", "opp_id").agg(pl.col("games").sum())
    ours = set(m.filter(pl.col("team_id") == our_team)["opp_id"].to_list())
    theirs = set(m.filter(pl.col("team_id") == their_team)["opp_id"].to_list())
    h2h = m.filter(pl.col("team_id") == our_team, pl.col("opp_id") == their_team)["games"].sum()
    shared = len((ours & theirs) - {our_team, their_team})
    h2h_games = int(h2h or 0)
    return {
        "shared_opponents": shared,
        "h2h_games": h2h_games,
        "comparable": rule.use_team_records
        and (shared >= rule.min_shared_opponents or h2h_games > 0),
        "team_records": rule.use_team_records,
    }


def team_start(ctx: Context, our_team: str, their_team: str, side: str) -> dict[str, Any]:
    """The draft chance before any lane counts: side start plus both teams' side records, or the
    side only when nothing links the two teams' records (D-147)."""
    their_side = "red" if side == "blue" else "blue"
    cov = coverage(ctx, our_team, their_team)
    recs = _side_records(ctx)
    side_wp = start_wp(ctx, side)
    ours = _part(recs[side], our_team, ctx.team_names.get(our_team, our_team), side)
    theirs = _part(
        recs[their_side], their_team, ctx.team_names.get(their_team, their_team), their_side
    )
    # Step by step on the log-odds scale, so each input's share of the start can be shown (D-145).
    x_side = _logit(side_wp)
    use = 1.0 if cov["comparable"] else 0.0  # unlinked records add nothing (D-147)
    x_ours = x_side + use * (_logit(ours["rate"]) - _logit(ours["league"]))
    x = x_ours + use * (_logit(1 - theirs["rate"]) - _logit(1 - theirs["league"]))
    start = _sigmoid(x)
    after_ours = _sigmoid(x_ours)
    steps = [
        {
            "key": "side",
            "label": f"{side.capitalize()} side, even game",
            "value": round(side_wp, 4),
            "delta": None,
        },
        {
            "key": "ours",
            "label": f"{ours['team']} on {side}",
            "value": round(after_ours, 4),
            "delta": round(after_ours - side_wp, 4),
        },
        {
            "key": "theirs",
            "label": f"{theirs['team']} on {their_side}",
            "value": round(start, 4),
            "delta": round(start - after_ours, 4),
        },
    ]
    return {
        "start": round(start, 4),
        "side_wp": round(side_wp, 4),
        "team_edge": round(start - side_wp, 4),
        "ours": ours,
        "theirs": theirs,
        "steps": steps,
        "their_view": round(1 - start, 4),
        # Formula terms (log-odds) and the same two teams with sides swapped (D-146).
        "terms": {
            "side": round(x_side, 4),
            "ours": round(x_ours - x_side, 4),
            "theirs": round(x - x_ours, 4),
            "total": round(x, 4),
        },
        "swapped": _swapped(ctx, our_team, their_team, side)
        if cov["comparable"]
        else round(start_wp(ctx, "red" if side == "blue" else "blue"), 4),
        "coverage": cov,
    }


def _swapped(ctx: Context, our_team: str, their_team: str, side: str) -> float:
    """Our start if the two teams swapped sides (same records, same rule)."""
    other = "red" if side == "blue" else "blue"
    recs = _side_records(ctx)
    ours = _part(recs[other], our_team, "", other)
    theirs = _part(recs[side], their_team, "", side)
    x = (
        _logit(start_wp(ctx, other))
        + (_logit(ours["rate"]) - _logit(ours["league"]))
        + (_logit(1 - theirs["rate"]) - _logit(1 - theirs["league"]))
    )
    return round(_sigmoid(x), 4)
