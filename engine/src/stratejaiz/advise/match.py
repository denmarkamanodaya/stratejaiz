"""`match_prep`: the full Match Prep report (P7, docs/04-chess-engine.md "Match Prep report").

Verdict, lane by lane, power-spike windows, the planner's line from 6:00 with branches, builds,
the opponent dossier and the Fearless note. Every number carries n; options, not orders (D-33).
"""

from __future__ import annotations

from typing import Any

from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.advise.draft_chance import draft_chance
from stratejaiz.advise.lane_estimate import estimate
from stratejaiz.advise.planning import options_at
from stratejaiz.advise.scout import locked_set, roster, scout_report
from stratejaiz.advise.team_start import team_start
from stratejaiz.planner.builds import build_for
from stratejaiz.planner.spikes import spike_windows

FIRST_DECISION_S = 360  # grubs open at 6:00; the planner's first useful decision point


def validate_comp(ctx: Context, comp: list[dict[str, str]], label: str) -> None:
    """Five picks, one per role, all known champions."""
    roles = [p["role"] for p in comp]
    if sorted(roles) != sorted(ROLES):
        raise AdviceError("BAD_COMP", f"{label} needs exactly one champion per role")
    for p in comp:
        ctx.check_champion(p["champion"])


def check_match_inputs(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    series_picks: list[list[str]],
) -> list[str]:
    """Validate teams, both comps and hard-Fearless locks (D-16). Returns the lock set."""
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    validate_comp(ctx, ours, "our comp")
    validate_comp(ctx, theirs, "their comp")
    locked = locked_set(series_picks)
    clash = sorted({p["champion"] for p in ours + theirs} & set(locked))
    if clash:
        raise AdviceError(
            "FEARLESS_LOCKED", f"locked by Fearless earlier in the series: {', '.join(clash)}"
        )
    return locked


def match_prep(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    side: str,
    game_number: int = 1,
    series_picks: list[list[str]] | None = None,
) -> dict[str, Any]:
    """The full report for one matchup."""
    locked = check_match_inputs(ctx, our_team, their_team, ours, theirs, series_picks or [])
    enemy = {p["role"]: p["champion"] for p in theirs}
    our_roster, their_roster = roster(ctx, our_team), roster(ctx, their_team)
    lanes = []
    for p in ours:
        est = estimate(
            ctx,
            p["role"],
            p["champion"],
            enemy[p["role"]],
            side,
            (our_roster.get(p["role"]), their_roster.get(p["role"])),
            (our_team, their_team),
        )
        lanes.append(
            {
                **est["report"],
                "p_lane": est["p_win"],
                "p_fair": est["p_fair"],
                "source": est["source"],
                "basis_games": est["basis_games"],
                "counted": est["counted"],
            }
        )
    # Side start plus both teams' side records (D-144), the same start the draft score uses.
    start_wp = team_start(ctx, our_team, their_team, side)["start"]
    # Only lanes with 10+ games of basis (matchup + player form) count (D-105, D-109); each
    # adds its own edge over the side's neutral lane, so the side counts once (H1, M8).
    counted = [lane for lane in lanes if lane["counted"]]
    chance = draft_chance(ctx, side, start_wp, [lane["p_lane"] for lane in counted])
    their_names = [p["champion"] for p in theirs]
    builds = [
        build_for(
            p,
            enemy[p["role"]],
            their_names,
            ctx.gold,
            ctx.engine.static_items,
            ctx.engine.static_champions,
        )
        for p in ours
    ]
    spikes = spike_windows(
        [(p["champion"], p["role"]) for p in ours],
        [(p["champion"], p["role"]) for p in theirs],
        ctx.table("power_spikes"),
        ctx.engine.gold["spike_bumps"],
    )
    scout = scout_report(ctx, their_team)
    their_roster = roster(ctx, their_team)
    return {
        "our_team": {"id": our_team, "name": ctx.team_names[our_team]},
        "their_team": {"id": their_team, "name": ctx.team_names[their_team]},
        "side": side,
        "game_number": game_number,
        "verdict": {
            "start_wp": round(start_wp, 4),
            "basis": "M1 at 0:00 on this side plus both teams' side records (D-144); each lane"
            " with 10+ games of basis (matchup plus player form, D-79, D-105, D-109) adds a fifth"
            " of its log-odds edge over the side's neutral lane",
            "lane_edge": chance["lane_edge"],
            "win_chance": chance["win"],
            "p_even": chance["p_even"],
            "lanes_counted": len(counted),
        },
        "lanes": lanes,
        "spikes": spikes,
        "plan": options_at(ctx, our_team, their_team, side, FIRST_DECISION_S),
        "builds": builds,
        "opponent": {
            "identity": scout["identity"],
            "tendencies": scout["tendencies"],
            "draft_priority": scout["draft_priority"],
            "players": scout["players"],
            "jungle": scout["jungle"],
            "head_to_head": scout["head_to_head"],
        },
        "fearless": {
            "locked": locked,
            "their_remaining_comfort": {
                role: [c for c in _comfort(ctx, their_roster.get(role)) if c not in locked][:5]
                for role in ROLES
            },
        },
    }


def _comfort(ctx: Context, player: dict[str, Any] | None) -> list[str]:
    if not player:
        return []
    pools = ctx.table("player_pools")
    rows = pools.filter(pools["player_id"] == player["player_id"]).sort("n_eff", descending=True)
    return rows["champion"].to_list()
