"""`game_plan`: Match Prep as a coach's game sheet (D-110, docs/design/game-plan-mock.html).

Win conditions, three phase columns (the planner's best option at each phase's decision point,
key timings, danger, gold check), lane-by-lane facts with builds, if/then cards from the M4
triggers, and what-if scenarios that re-run the planner from a changed state.

Pure over the context. Every number carries n. The web fills fixed sentence templates from these
fields (hard rule 3), and every option is shown as "what pros did", never an order (rule 11).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import AdviceError, Context, cache_key, memo
from stratejaiz.advise.draft_analysis import THEIR_COMFORT_EDGE
from stratejaiz.advise.dragons import top_drop
from stratejaiz.advise.fights import plan_facts
from stratejaiz.advise.match import match_prep
from stratejaiz.advise.planning import options_at
from stratejaiz.advise.scout import roster
from stratejaiz.advise.snowball import parts as snowball_parts
from stratejaiz.advise.team_champions import team_records
from stratejaiz.advise.timeline import (
    _enemy_expectations,
    _enemy_jungle,
    _gank_risk,
    _objective_markers,
)
from stratejaiz.settings import LaneSettings

LOW_DATA_N = 10
PUSH_AT = LaneSettings().push_at  # default: lane estimate at or above this plays forward (D-152)
SURVIVE_AT = LaneSettings().survive_at  # default: at or below this plays for even farm
JUNGLE_LOOK_S = 180  # their jungler's usual zone at 3:00 (first clear done)
GANK_UNTIL_S = 840
TIMINGS_PER_PHASE = 6
LANE_OF = {"top": "top", "mid": "mid", "bot": "bot", "support": "bot"}

PHASES: tuple[dict[str, Any], ...] = (
    {"key": "laning", "name": "Laning", "from_s": 0, "to_s": 840, "decision_s": 360},
    {"key": "mid", "name": "Mid game", "from_s": 840, "to_s": 1560, "decision_s": 900},
    {"key": "late", "name": "Late", "from_s": 1560, "to_s": 2100, "decision_s": 1560},
)

# What-if states. `t` is when the state starts; phases decided at or after it use the overrides.
SCENARIOS: dict[str, dict[str, Any]] = {
    "plan": {"label": "Game goes to plan", "t": None, "overrides": {}},
    "dragon_lost": {"label": "We lose first dragon", "t": 420, "overrides": {"dragons_enemy": 1}},
    "dragon_taken": {"label": "We take first dragon", "t": 420, "overrides": {"dragons_own": 1}},
    "first_blood_them": {
        "label": "They get first blood",
        "t": 240,
        "overrides": {"kills_diff": -1},
    },
    "behind": {
        "label": "We're 1,500 gold behind at 15:00",
        "t": 900,
        "overrides": {"gold_diff": -1500},
    },
    "ahead": {
        "label": "We're 1,500 gold ahead at 15:00",
        "t": 900,
        "overrides": {"gold_diff": 1500},
    },
}


def scenario_of(key: str) -> dict[str, Any]:
    """The what-if state for a key, or UNKNOWN_SCENARIO."""
    if key not in SCENARIOS:
        raise AdviceError("UNKNOWN_SCENARIO", f"unknown scenario {key}")
    return SCENARIOS[key]


def decision_for(phase: dict[str, Any], scen: dict[str, Any]) -> tuple[int, dict[str, float]]:
    """The clock the planner runs at for a phase, and the state overrides it uses.

    A scenario that starts inside a phase moves that phase's decision to the scenario's clock
    (when later), so "we lose first dragon" changes the laning plan, not only later phases.
    """
    t, start = phase["decision_s"], scen["t"]
    if start is None:
        return t, {}
    if phase["from_s"] <= start < phase["to_s"]:
        t = max(t, start)
    return t, (dict(scen["overrides"]) if t >= start else {})


def zone_label(zone: str) -> str:
    """Side-relative jungle zone (`own` = the jungler's side) in our words."""
    side, _, rest = zone.partition("_jungle_")
    if rest:
        return f"{'their' if side == 'own' else 'our'} {rest}-side jungle"
    return zone.replace("_", " ")


def lane_style(
    p_lane: float, counted: bool, push_at: float = PUSH_AT, survive_at: float = SURVIVE_AT
) -> str:
    """Push / even / survive from the side-neutral lane value (`p_fair`, H1: 0.5 = as good as
    a mirror lane on this side); lanes without basis read as even."""
    if not counted:
        return "even"
    return "push" if p_lane >= push_at else "survive" if p_lane <= survive_at else "even"


def _gank_peak(ganks: dict[tuple[str, int], dict], lane: str | None) -> dict[str, Any] | None:
    rows = [
        {"lane": ln, "t": t, **v}
        for (ln, t), v in ganks.items()
        if t <= GANK_UNTIL_S and (lane is None or ln == lane)
    ]
    return max(rows, key=lambda r: (r["p"], -r["t"])) if rows else None


def _jungler_at(jungle: dict[int, dict], scope: str, t: int) -> dict[str, Any] | None:
    z = jungle.get(t)
    if not z or not z["zones"]:
        return None
    top = z["zones"][0]
    return {
        "t": t,
        "zone": top["zone"],
        "label": zone_label(str(top["zone"])),
        "p": top["p"],
        "n": z["n"],
        "low_data": z["low_data"],
        "scope": scope,
    }


def _in(phase: dict[str, Any], t: float | None) -> bool:
    return t is not None and phase["from_s"] <= t < phase["to_s"]


def _windows(spikes: dict[str, Any], phase: dict[str, Any]) -> dict[str, list[dict[str, int]]]:
    """Spike windows (minutes) that overlap the phase: ours = fight, theirs = danger."""
    lo, hi = phase["from_s"] / 60, phase["to_s"] / 60
    out: dict[str, list[dict[str, int]]] = {"ours": [], "theirs": []}
    for w in spikes["windows"]:
        if w["to"] >= lo and w["from"] < hi:
            key = "ours" if w["kind"] == "fight" else "theirs"
            out[key].append({"from": int(w["from"]), "to": int(w["to"])})
    return out


def _timings(
    phase: dict[str, Any],
    objectives: list[dict],
    spikes: dict[str, Any],
    drop: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for o in objectives:
        t = o["their_first_take_s"] or o["typical_s"]
        if _in(phase, t):
            rows.append(
                {
                    "t": int(t),
                    "kind": "objective",
                    "objective": o["objective"],
                    "their_first_rate": o["their_first_rate"],
                    "n": o["their_n"] or o["n"],
                }
            )
    for s in spikes["spikes"]:
        if _in(phase, s["p50"]) and s["spike"] != "level_6":
            rows.append(
                {
                    "t": int(s["p50"]),
                    "kind": "spike",
                    "team": s["team"],
                    "champion": s["champion"],
                    "spike": s["spike"],
                    "n": None,
                }
            )
    rows.sort(key=lambda r: r["t"])
    rows = rows[:TIMINGS_PER_PHASE]
    if drop and _in(phase, drop["t"]):  # their usual Herald release always shows (D-116)
        rows.append(
            {
                "t": int(drop["t"]),
                "kind": "drop",
                "lane": drop["lane"],
                "share": drop["share"],
                "n": drop["n"],
            }
        )
        rows.sort(key=lambda r: r["t"])
    return rows


def _gold(ctx: Context, ours: list[dict[str, str]], t: int) -> list[dict[str, Any]]:
    gold = ctx.table("gold_curves_champion")
    out = []
    for p in ours:
        row = gold.filter(
            pl.col("champion") == p["champion"], pl.col("role") == p["role"], pl.col("t") == t
        )
        if row.height:
            n = int(row["n"][0])
            out.append(
                {
                    "role": p["role"],
                    "champion": p["champion"],
                    "gold_p50": round(float(row["p50"][0])),
                    "n": n,
                    "low_data": n < LOW_DATA_N,
                }
            )
    return out


def _phase(
    ctx: Context, match: dict[str, Any], phase: dict[str, Any], scen: dict[str, Any]
) -> dict[str, Any]:
    t, overrides = decision_for(phase, scen)
    opts = options_at(
        ctx, match["our_team"], match["their_team"], match["side"], t, overrides or None
    )
    spikes = match["spikes"]
    their_spikes = [
        {"champion": s["champion"], "spike": s["spike"], "t": int(s["p50"])}
        for s in spikes["spikes"]
        if s["team"] == "theirs" and _in(phase, s["p50"]) and s["spike"] != "level_6"
    ]
    return {
        "key": phase["key"],
        "name": phase["name"],
        "from_s": phase["from_s"],
        "to_s": phase["to_s"],
        "decision_s": t,
        "scenario_applied": bool(overrides),
        "windows": _windows(spikes, phase),
        "start_wp": opts["start_wp"],
        "options": opts["options"],
        "line": opts["line"],
        "caveat": opts["caveat"],
        "timings": _timings(phase, match["objectives"], spikes, match["drop"]),
        "danger": {
            "jungler": _jungler_at(match["jungle"], match["jungle_scope"], JUNGLE_LOOK_S)
            if phase["key"] == "laning"
            else None,
            "first_gank": _gank_peak(match["ganks"], None) if phase["key"] == "laning" else None,
            "their_spikes": their_spikes[:3],
        },
        "gold": _gold(ctx, match["ours"], phase["to_s"]),
    }


def _their_comfort(
    ctx: Context, their_team: str, theirs: list[dict[str, str]]
) -> list[dict[str, Any]]:
    recs = team_records(ctx).filter(pl.col("team_id") == their_team)
    by_champ = {r["champion"]: r for r in recs.to_dicts()}
    out = []
    for p in theirs:
        r = by_champ.get(p["champion"])
        if r and r["picks"] >= LOW_DATA_N and r["edge"] >= THEIR_COMFORT_EDGE:
            out.append(
                {
                    "role": p["role"],
                    "champion": p["champion"],
                    "games": int(r["picks"]),
                    "wins": int(r["wins"]),
                    "edge": round(float(r["edge"]), 4),
                    "base_wr": round(float(r["base_wr"]), 4),
                    "n": int(r["picks"]),
                }
            )
    return sorted(out, key=lambda r: -r["edge"])


def _snowball(ident: dict[str, Any] | None) -> dict[str, Any] | None:
    """Their lead conversion and comebacks with the games behind each (H2, H3); None when either
    rate is missing (a team that never led or never trailed at 15:00)."""
    if ident is None:
        return None
    lead, behind = snowball_parts(ident).values()
    if lead is None or behind is None:
        return None
    return {
        "lead_conversion": round(lead["rate"], 3),
        "comeback_rate": round(behind["rate"], 3),
        "n": lead["n"],
        "lead_n": lead["n"],
        "behind_n": behind["n"],
        "low_data": lead["low_data"] or behind["low_data"],
    }


def _conditions(ctx: Context, prep: dict[str, Any], theirs: list[dict[str, str]]) -> dict:
    counted = [ln for ln in prep["lanes"] if ln["counted"]]
    identity = prep["opponent"]["identity"]
    ident = identity[0] if identity else None
    objectives = [o for o in prep["_objectives"] if o["their_first_rate"] is not None]
    top_obj = max(objectives, key=lambda o: o["their_first_rate"], default=None)
    return {
        # Favoured / behind against the side's neutral lane, not 50% (H1).
        "edges": sorted([ln for ln in counted if ln["p_fair"] > 0.5], key=lambda ln: -ln["p_fair"]),
        "weak": sorted([ln for ln in counted if ln["p_fair"] < 0.5], key=lambda ln: ln["p_fair"]),
        "lanes_counted": len(counted),
        "their_comfort": _their_comfort(ctx, prep["their_team"]["id"], theirs),
        "windows": {
            "ours": [w for w in prep["spikes"]["windows"] if w["kind"] == "fight"],
            "theirs": [w for w in prep["spikes"]["windows"] if w["kind"] == "danger"],
        },
        "snowball": _snowball(ident),
        "objective": None
        if top_obj is None
        else {
            "objective": top_obj["objective"],
            "their_first_rate": top_obj["their_first_rate"],
            "t": top_obj["their_first_take_s"],
            "n": top_obj["their_n"],
            "low_data": top_obj["their_n"] < LOW_DATA_N,
        },
    }


def _lanes(prep: dict[str, Any], match: dict[str, Any], rule: LaneSettings) -> list[dict[str, Any]]:
    builds = {b["role"]: b for b in prep["builds"]}
    expect = {e["role"]: e for e in match["expectations"]}
    out = []
    for ln in prep["lanes"]:
        role = ln["role"]
        b = builds.get(role, {"core": [], "situational": []})
        core = b["core"][0] if b["core"] else None
        lane = LANE_OF.get(role)
        out.append(
            {
                "role": role,
                "ours": ln["ours"],
                "theirs": ln["theirs"],
                "p_lane": ln["p_lane"],
                "p_fair": ln["p_fair"],
                "counted": ln["counted"],
                "basis_games": ln["basis_games"],
                "n": ln["n"],
                "style": lane_style(ln["p_fair"], ln["counted"], rule.push_at, rule.survive_at),
                "gd15": ln.get("gd15"),
                "lane_kill_rate": ln.get("lane_kill_rate"),
                "lane_death_rate": ln.get("lane_death_rate"),
                "gank_peak": _gank_peak(match["ganks"], lane) if lane else None,
                "jungler": _jungler_at(match["jungle"], match["jungle_scope"], JUNGLE_LOOK_S)
                if role == "jungle"
                else None,
                "their_laner": expect.get(role),
                "core": None
                if core is None
                else {
                    "items": core["path"].split(" > "),
                    "n": core["n"],
                    "win_rate": round(core["wr"], 3),
                    "low_data": core["low_data"],
                },
                "situational": [
                    {"item": s["item"], "why": s["why"], "n": s["n"]}
                    for s in b["situational"]
                    if core is None or s["item"] not in core["path"].split(" > ")
                ][:2],
            }
        )
    return out


def _their_cards(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """If/then cards from this opponent's own fights (D-118): what they do after a won fight
    and after an ace. No win-chance change is known for these, so `dwp_mean` stays empty."""
    out = []
    for trigger, key in (("their_fight_won", "after_win"), ("their_ace", "after_ace")):
        f = facts[key]
        if not f["n"]:
            continue
        nxt = sorted((x for x in f["next"] if x["share"]), key=lambda x: -x["share"])[:3]
        out.append(
            {
                "trigger": trigger,
                "n": f["n"],
                "dwp_mean": None,
                "low_data": f["low_data"],
                "scope": "them",
                "next": [{"action": x["next"], "share": round(x["share"], 3)} for x in nxt],
            }
        )
    return out


def _theirs(ctx: Context, their_team: str) -> dict[str, dict[str, Any]]:
    """This opponent's own row per trigger: n and the share of each follow-up (D-149)."""
    if ctx.trigger_teams is None:
        return {}
    rows = ctx.trigger_teams.filter(pl.col("team_id") == their_team).to_dicts()
    return {r["trigger"]: r for r in rows}


def _if_then(ctx: Context, facts: dict[str, Any], their_team: str) -> list[dict[str, Any]]:
    """If/then cards: this opponent's fight follow-ups first, then what all pros did after each
    league trigger, with the win chance 3 minutes later per follow-up, when the trigger usually
    happens, and how often this opponent did the same follow-ups (D-149)."""
    out = _their_cards(facts)
    theirs = _theirs(ctx, their_team)
    for r in ctx.triggers.sort("n", descending=True).to_dicts():
        shares = sorted(
            ((k.removeprefix("share_"), v) for k, v in r.items() if k.startswith("share_")),
            key=lambda kv: -kv[1],
        )
        own = theirs.get(r["trigger"])
        when = (
            [int(r["t_p25"]), int(r["t_med"]), int(r["t_p75"])]
            if r.get("t_med") is not None
            else None
        )
        out.append(
            {
                "trigger": r["trigger"],
                "n": int(r["n"]),
                "dwp_mean": round(float(r["dwp_mean"]), 4),
                "low_data": bool(r["low_data"]),
                "scope": "league",
                "when": when,
                "their_n": int(own["n"]) if own else 0,
                "next": [
                    {
                        "action": a,
                        "share": round(s, 3),
                        "n": int(r.get(f"n_{a}") or 0),
                        "win_after": round(float(r[f"win_{a}"]), 4)
                        if r.get(f"win_{a}") is not None
                        else None,
                        "their_share": round(float(own[f"share_{a}"]), 3) if own else None,
                    }
                    for a, s in shares[:3]
                    if s > 0
                ],
            }
        )
    return out


STORY_ITEM_SPIKES = 3  # per team: the item spikes with the biggest win-chance bump
KIND_ORDER = {
    "phase": 0,
    "decision": 1,
    "line": 2,
    "objective": 3,
    "baron": 3,
    "drop": 4,
    "gank": 5,
    "spike": 6,
}


def _reply(step: dict[str, Any] | None) -> dict[str, Any] | None:
    replies = (step or {}).get("replies") or []
    if not replies:
        return None
    r = replies[0]
    return {
        "reply": r["reply"],
        "p": r["p"],
        "n": r["n"],
        "low_data": r["fallback"] or r["n"] < LOW_DATA_N,
    }


def _spike_beats(spikes: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for team in ("ours", "theirs"):
        mine = [s for s in spikes["spikes"] if s["team"] == team]
        sixes = [s for s in mine if s["spike"] == "level_6"]
        items = sorted(
            (s for s in mine if s["spike"] != "level_6"), key=lambda s: -abs(s["wp_bump"])
        )[:STORY_ITEM_SPIKES]
        picks = items + ([min(sixes, key=lambda s: s["p50"])] if sixes else [])
        out += [
            {
                "t": int(s["p50"]),
                "kind": "spike",
                "team": team,
                "champion": s["champion"],
                "role": s["role"],
                "spike": s["spike"],
            }
            for s in picks
        ]
    return out


def _phase_beats(phase: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"t": phase["from_s"], "kind": "phase", "phase": phase["key"]}]
    opts, steps = phase["options"], phase["line"]["steps"]
    if opts:
        first = steps[0] if steps and steps[0]["action"] == opts[0]["action"] else None
        out.append(
            {
                "t": phase["decision_s"],
                "kind": "decision",
                "phase": phase["key"],
                "action": opts[0]["action"],
                "dwp": opts[0]["dwp"],
                "n": opts[0]["n"],
                "wp_after": opts[0]["wp_after"],
                "runner_up": {"action": opts[1]["action"], "dwp": opts[1]["dwp"]}
                if len(opts) > 1
                else None,
                "reply": _reply(first),
            }
        )
    for s in steps[1:]:
        if phase["decision_s"] < s["t"] < phase["to_s"]:
            out.append(
                {
                    "t": s["t"],
                    "kind": "line",
                    "phase": phase["key"],
                    "action": s["action"],
                    "dwp": s["dwp"],
                    "n": s["n"],
                    "wp_after": s["wp_after"],
                    "reply": _reply(s),
                }
            )
    for tm in phase["timings"]:
        if tm["kind"] == "objective":
            out.append(
                {
                    "t": tm["t"],
                    "kind": "objective",
                    "phase": phase["key"],
                    "objective": tm["objective"],
                    "their_first_rate": tm["their_first_rate"],
                    "n": tm["n"],
                }
            )
        elif tm["kind"] == "drop":
            out.append(
                {
                    "t": tm["t"],
                    "kind": "drop",
                    "phase": phase["key"],
                    "lane": tm["lane"],
                    "p": tm["share"],
                    "n": tm["n"],
                }
            )
    gank = phase["danger"]["first_gank"]
    if gank:
        out.append({"t": gank["t"], "kind": "gank", "phase": phase["key"], **gank})
    return out


def _baron_beat(facts: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Their usual first Baron with what they do with it (D-118)."""
    first, took = (facts or {}).get("first"), (facts or {}).get("took")
    if not first or first["first_s_p50"] is None or not took:
        return []
    return [
        {
            "t": first["first_s_p50"],
            "kind": "baron",
            "p": first["took_first_share"],
            "n": first["games"],
            "low_data": first["low_data"],
            "towers": took["towers"],
            "ended": took["ended_share"],
            "barons": took["barons"],
        }
    ]


def story(
    phases: list[dict[str, Any]], spikes: dict[str, Any], facts: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Story beats for Play (D-111): phase starts, decisions and the pros' line, objective
    windows, their first gank, their usual Baron and the biggest power spikes, in clock order."""
    beats = [b for p in phases for b in _phase_beats(p)] + _spike_beats(spikes) + _baron_beat(facts)
    beats = [b for b in beats if 0 <= b["t"] <= phases[-1]["to_s"]]
    for b in beats:
        b.setdefault(
            "phase", next(p["key"] for p in phases if b["t"] < p["to_s"] or p is phases[-1])
        )
    beats.sort(key=lambda b: (b["t"], KIND_ORDER[b["kind"]]))
    return beats


def game_plan(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    side: str,
    game_number: int = 1,
    series_picks: list[list[str]] | None = None,
    scenario: str = "plan",
) -> dict[str, Any]:
    """The whole game sheet for one matchup under one what-if scenario."""
    key = cache_key(
        "game_plan", our_team, their_team, ours, theirs, side, game_number, series_picks, scenario
    )
    return memo(
        ctx,
        key,
        lambda: _game_plan(
            ctx, our_team, their_team, ours, theirs, side, game_number, series_picks, scenario
        ),
    )


def _game_plan(
    ctx: Context,
    our_team: str,
    their_team: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    side: str,
    game_number: int,
    series_picks: list[list[str]] | None,
    scenario: str,
) -> dict[str, Any]:
    scen = scenario_of(scenario)
    prep = match_prep(ctx, our_team, their_team, ours, theirs, side, game_number, series_picks)
    their_roster = {r: p["player_id"] for r, p in roster(ctx, their_team).items() if p}
    jungler = their_roster.get("jungle")
    jungle, scope = _enemy_jungle(ctx, their_team, jungler)
    match = {
        "our_team": our_team,
        "their_team": their_team,
        "side": side,
        "ours": ours,
        "spikes": prep["spikes"],
        "objectives": _objective_markers(ctx, their_team),
        "ganks": _gank_risk(ctx, their_team),
        "jungle": jungle,
        "jungle_scope": scope,
        "expectations": _enemy_expectations(ctx, theirs, their_roster),
        "drop": top_drop(ctx, their_team),
    }
    facts = plan_facts(ctx, their_team)
    verdict = prep["verdict"]
    return {
        "our_team": prep["our_team"],
        "their_team": prep["their_team"],
        "side": side,
        "scenario": scenario,
        "scenarios": [
            {"key": k, "label": v["label"], "t": v["t"], "overrides": v["overrides"]}
            for k, v in SCENARIOS.items()
        ],
        "estimate": {
            "start_wp": verdict["start_wp"],
            "lane_edge": verdict["lane_edge"],
            "lanes_counted": verdict["lanes_counted"],
            "wp": verdict["win_chance"],
            "p_even": verdict["p_even"],
        },
        "conditions": _conditions(ctx, {**prep, "_objectives": match["objectives"]}, theirs),
        "phases": (phases := [_phase(ctx, match, p, scen) for p in PHASES]),
        "story": story(phases, prep["spikes"], facts),
        "spike_curve": prep["spikes"]["curve"],
        "lanes": _lanes(prep, match, ctx.settings.lane),
        "if_then": _if_then(ctx, facts, their_team),
        "notes": [
            "Options are what pro teams did in similar states and how often it worked; "
            "objective moves assume the take succeeds.",
            "Lane estimates count only lanes with 10+ games of basis (matchup plus player form).",
        ],
    }
