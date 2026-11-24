"""Lane estimate: matchup games blended with both players' form on their champions (D-109). Pure.

    form      = shrunk win rate on the champion (toward the player's own overall) - overall
                (team record on the champion when the player has too few games on it)
    side edge = p_even(side) - 0.5      (the side's neutral lane, M2 intercept; draft_chance)
    prior     = 0.5 + side edge + (form_ours - form_theirs) / 2          clamped to 0.05..0.95
    W         = min(form games ours, form games theirs, form_prior_games)
    p_lane    = (n_matchup * p_matchup + W * prior) / (n_matchup + W)
    basis     = n_matchup + W           (audit L2: the capped weight, not the raw form games)

p_matchup is the M2 lane win chance for the pairing (already side-aware). The lane counts toward
the draft win chance when the basis reaches 10 (hard rule 4). `p_fair` is the lane measured
against the side's neutral lane (0.5 = as good as a mirror lane); thresholds read it (H1).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.draft_chance import fair, p_even
from stratejaiz.advise.lanes import lane_report
from stratejaiz.settings import LaneSettings, UsageSettings

LOW_DATA_N = 10


def _player_record(ctx: Context, player_id: str, champion: str | None) -> tuple[int, int, int, int]:
    """(games on champion, wins on champion, games overall, wins overall) from player pools."""
    pool = ctx.table("player_pools").filter(pl.col("player_id") == player_id)
    total_n, total_w = int(pool["n"].sum()), int(pool["wins"].sum())
    champ = pool.filter(pl.col("champion") == champion) if champion else pool.head(0)
    return (int(champ["n"].sum()), int(champ["wins"].sum()), total_n, total_w)


def _team_record(ctx: Context, team_id: str, role: str, champion: str) -> tuple[int, int, int, int]:
    """(games, wins) of the team on the champion in this role, and the team's overall record."""
    rc = ctx.table("team_role_champions").filter(pl.col("team_id") == team_id)
    champ = rc.filter(pl.col("role") == role, pl.col("champion") == champion)
    org = ctx.table("org_matchups").filter(pl.col("team_id") == team_id)
    return (
        int(champ["picks"].sum()),
        int(champ["wins"].sum()),
        int(org["games"].sum()),
        int(org["wins"].sum()),
    )


def prior_of(side_edge: float, form_ours: float, form_theirs: float) -> float:
    """Lane prior from the side edge and both players' form, clamped to 0.05..0.95."""
    return min(0.95, max(0.05, 0.5 + side_edge + (form_ours - form_theirs) / 2))


def blend(n_match: int, p_match: float, prior: float, weight: float) -> float:
    """Matchup evidence over the form prior: (n * p_matchup + W * prior) / (n + W)."""
    return (
        (n_match * p_match + weight * prior) / (n_match + weight)
        if n_match + weight > 0
        else p_match
    )


def form(
    ctx: Context,
    player: dict[str, Any] | None,
    team_id: str,
    role: str,
    champion: str,
    usage: UsageSettings,
    lane: LaneSettings,
) -> dict[str, Any]:
    """A side's form on its champion: how much better than its own average it does on it."""
    source, n, w, tn, tw = "none", 0, 0, 0, 0
    if player:
        n, w, tn, tw = _player_record(ctx, player["player_id"], champion)
        source = "player"
    if n < lane.min_player_games:
        n, w, tn, tw = _team_record(ctx, team_id, role, champion)
        source = "team" if n else "none"
    overall = tw / tn if tn else 0.5
    k = usage.prior_games
    shrunk = (w + k * overall) / (n + k) if n + k else overall
    return {
        "source": source,
        "games": n,
        "wins": w,
        "overall_wr": round(overall, 4),
        "shrunk_wr": round(shrunk, 4),
        "form": round(shrunk - overall, 4) if n else 0.0,
    }


def estimate(
    ctx: Context,
    role: str,
    ours: str,
    theirs: str,
    side: str,
    sides: tuple[dict[str, Any] | None, dict[str, Any] | None],
    teams: tuple[str, str],
    settings: tuple[UsageSettings, LaneSettings] | None = None,
) -> dict[str, Any]:
    """Blended lane estimate with every part behind it."""
    usage, lane = settings or (ctx.settings.usage, ctx.settings.lane)
    report = lane_report(ctx, role, ours, theirs, side)
    f_ours = form(ctx, sides[0], teams[0], role, ours, usage, lane)
    f_theirs = form(ctx, sides[1], teams[1], role, theirs, usage, lane)
    even = p_even(ctx, side)
    prior = prior_of(even - 0.5, f_ours["form"], f_theirs["form"])
    weight = min(f_ours["games"], f_theirs["games"], lane.form_prior_games)
    n_match = report["n"]
    p_lane = blend(n_match, report["p_win"], prior, weight)
    # The form prior adds only the weight it actually gets (capped), never the raw form games.
    basis = n_match + weight
    source = "matchup" if weight == 0 else "form" if n_match == 0 else "form + matchup"
    return {
        "p_win": round(p_lane, 4),
        "p_fair": round(fair(p_lane, even), 4),
        "p_matchup": report["p_win"],
        "n": n_match,
        "low_data": report["low_data"],
        "prior": round(prior, 4),
        "prior_weight": round(weight, 2),
        "basis_games": int(basis),
        "counted": basis >= LOW_DATA_N and (n_match > 0 or weight > 0),
        "source": source,
        "form_ours": f_ours,
        "form_theirs": f_theirs,
        "report": report,
    }
