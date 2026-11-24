"""Ask handlers (PQ Q3): one function per intent, the only Ask code that calls engine functions.

Each handler takes the loaded context, the parsed slots (names plus `team_id` / `opp_id`) and
the on-screen context, calls the existing engine function the plan names
(`docs/phases/phase-q-ask-engine.md`, Intent catalogue v1) and returns facts for `compose`.
Every number in the facts is copied from that engine result; no new statistic is made here.
A question that parses but has no data gets an explicit "no games in this window" line.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import polars as pl

from stratejaiz.advise import champions, lanes, orgs, scorecard, team_champions, usage
from stratejaiz.advise.ask.templates import (
    ACTION_WORDS,
    AREA_VALUE_WORDS,
    FORMULAS,
    HELP_EXAMPLES,
    NO_DATA_SUBJECT,
    OBJECTIVE_WORDS,
    TRIGGER_WORDS,
)
from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.advise.draft_analysis import draft_score
from stratejaiz.advise.dragons import dragons_report
from stratejaiz.advise.fights import plan_facts
from stratejaiz.advise.team_start import team_start

Facts = dict[str, Any]
# Engine errors that mean "nothing in this window", answered as such; others go to the API (422).
NO_DATA_CODES = frozenset({"UNKNOWN_PATCH", "NO_MATCHUP"})
TOP_OPTIONS = 3
# Where an intent's numbers live (for answers built without a handler result).
INTENT_CITES = {
    "head_to_head": "orgs",
    "team_record": "orgs",
    "side_record": "orgs",
    "team_comfort": "orgs",
    "champion_stats": "champions",
    "who_they_play": "stratejaiz",
    "draft_chance": "open",
}
# objective slot -> objective_windows key
WINDOW_KEYS = {"grubs": "void_grub"}
# team_score area slot -> scorecard area key
AREA_KEYS = {"draft": "comfort"}
AREA_UNITS = {
    "early": ("gold", None),
    "objectives": ("pct", None),
    "teamfights": ("pct", None),
    "vision": ("count", "decimal"),
    "comfort": ("pts", None),
}


def num(value: float, unit: str, n: int | None = None, fmt: str | None = None) -> dict[str, Any]:
    """A number hole: an engine value with its unit and sample size."""
    out: dict[str, Any] = {"value": value, "unit": unit, "n": n}
    if fmt:
        out["fmt"] = fmt
    return out


def line(t: str, w: dict[str, str] | None = None, /, **x: dict[str, Any]) -> dict[str, Any]:
    """One template line with its word and number holes."""
    return {"t": t, "w": w or {}, "x": x}


def no_data(subject: str, cite: str, key: str = "no_data") -> Facts:
    """The explicit empty answer: a question that parsed but has no games behind it."""
    return {"lines": [line(key, {"subject": subject})], "cites": [cite]}


def _window(slots: dict[str, str]) -> str:
    return f" on patch {slots['patch']}" if slots.get("patch") else ""


def _sep(i: int, total: int) -> str:
    return "." if i == total - 1 else ";"


# ---------------------------------------------------------------- team intents


def team_record(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """W-L, win rate and the blue / red split (`orgs.org_report`)."""
    rep = orgs.org_report(ctx, slots["team_id"], slots.get("patch"))
    rec = rep["record"]
    if not rec["games"]:
        return no_data(slots["team"], "orgs")
    w = {"team": slots["team"], "window": _window(slots)}
    lines = [
        line(
            "team_record",
            w,
            wins=num(rec["wins"], "count", rec["games"]),
            losses=num(rec["losses"], "count", rec["games"]),
            win_rate=num(rec["win_rate"], "pct", rec["games"]),
        )
    ]
    blue, red = rep["sides"]["blue"], rep["sides"]["red"]
    if blue["games"] and red["games"]:
        lines.append(
            line(
                "team_sides",
                blue=num(blue["wins"], "games", blue["games"]),
                red=num(red["wins"], "games", red["games"]),
            )
        )
    else:
        side, other = ("blue", "red") if blue["games"] else ("red", "blue")
        s = rep["sides"][side]
        lines.append(
            line(
                "team_one_side",
                {"side": side, "other": other},
                side=num(s["wins"], "games", s["games"]),
            )
        )
    return {"lines": lines, "cites": ["orgs"], "engine": {"record": rec, "sides": rep["sides"]}}


def side_record(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Wins and win rate on one side (`orgs.org_report` sides)."""
    rep = orgs.org_report(ctx, slots["team_id"], slots.get("patch"))
    side = rep["sides"][slots["side"]]
    if not side["games"]:
        return no_data(f"{slots['team']} on {slots['side']} side", "orgs")
    w = {"team": slots["team"], "side": slots["side"], "window": _window(slots)}
    lines = [
        line(
            "side_record",
            w,
            side_wins=num(side["wins"], "games", side["games"]),
            side_rate=num(side["win_rate"], "pct", side["games"]),
        ),
        line(
            "side_overall", all_rate=num(rep["record"]["win_rate"], "pct", rep["record"]["games"])
        ),
    ]
    return {"lines": lines, "cites": ["orgs"], "engine": {"side": side, "record": rep["record"]}}


def head_to_head(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Games and wins each way between two teams (`orgs.matchup_detail`)."""
    rep = orgs.matchup_detail(ctx, slots["team_id"], slots["opp_id"], slots.get("patch"))
    s = rep["summary"]
    w = {"team": slots["team"], "opp": slots["opp"], "window": _window(slots)}
    games = s["games"]
    return {
        "lines": [
            line(
                "head_to_head",
                w,
                games=num(games, "count"),
                wins=num(s["wins"], "count", games),
                losses=num(s["losses"], "count", games),
            )
        ],
        "cites": ["orgs"],
        "engine": s,
    }


def _window_row(ctx: Context, team_id: str, objective: str) -> dict[str, Any] | None:
    key = WINDOW_KEYS.get(objective, objective)
    rows = ctx.table("objective_windows").filter(
        pl.col("team_id") == team_id, pl.col("objective") == key
    )
    return rows.row(0, named=True) if rows.height else None


def first_objective(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """First dragon / Baron rate from the org record; other objectives from the plan's windows."""
    team_id, objective = slots["team_id"], slots["objective"]
    w = {"team": slots["team"], "objective": OBJECTIVE_WORDS.get(objective, objective)}
    if objective in ("dragon", "baron"):
        rep = orgs.org_report(ctx, team_id)
        rec = rep["record"]
        rate = rec[f"first_{objective}_rate"]
        if rate is None:
            return no_data(slots["team"], "orgs")
        x = {"rate": num(rate, "pct", rec["games"])}
        return {"lines": [line("first_objective", w, **x)], "cites": ["orgs"], "engine": rec}
    row = _window_row(ctx, team_id, objective)
    if row is None or row["first_rate"] is None:
        return no_data(f"{slots['team']} and {w['objective']}", "plan")
    x = {"rate": num(row["first_rate"], "pct", int(row["games"]))}
    return {"lines": [line("first_objective", w, **x)], "cites": ["plan"], "engine": row}


def objective_timing(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Median clock of their first take (`objective_windows`, as the game plan shows it)."""
    objective = slots["objective"]
    w = {"team": slots["team"], "objective": OBJECTIVE_WORDS.get(objective, objective)}
    row = _window_row(ctx, slots["team_id"], objective)
    if row is None or row["p50"] is None:
        return no_data(f"{slots['team']} and {w['objective']}", "plan")
    n = int(row["n"])
    lines = [
        line(
            "objective_timing",
            w,
            median=num(row["p50"], "clock", n),
            early=num(row["p25"], "clock", n),
            late=num(row["p75"], "clock", n),
        )
    ]
    league = _window_row(ctx, "*", objective)
    if league and league["p50"] is not None:
        lines.append(
            line("objective_timing_league", w, league=num(league["p50"], "clock", int(league["n"])))
        )
    return {"lines": lines, "cites": ["plan"], "engine": {"team": row, "league": league}}


def dragon_elements(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Elements they fight for and give up, by Settings thresholds (`dragons.dragons_report`)."""
    rep = dragons_report(ctx, slots["team_id"], "blue")
    summary = rep["summary"]
    if not rep["elements"] or summary is None:
        return no_data(slots["team"], "plan")
    by = {e["element"]: e for e in rep["elements"]}
    w = {"team": slots["team"]}
    lines = []
    if summary["first_drake_share"] is not None:
        lines.append(
            line(
                "dragon_intro", w, first=num(summary["first_drake_share"], "pct", summary["games"])
            )
        )
    for head, names in (("dragon_fight", rep["fight_for"]), ("dragon_give", rep["give_up"])):
        if not names:
            continue
        lines.append(line(head))
        for i, name in enumerate(names):
            e = by[name]
            item_w = {"element": name.capitalize(), "sep": _sep(i, len(names))}
            lines.append(line("dragon_item", item_w, share=num(e["share"], "pct", e["drakes"])))
    counted = [e for e in rep["elements"] if e["share"] is not None]
    if not rep["fight_for"] and not rep["give_up"] and counted:
        most = max(counted, key=lambda e: e["share"])
        least = min(counted, key=lambda e: e["share"])
        lines.append(
            line(
                "dragon_none",
                {"most": most["element"], "least": least["element"]},
                most=num(most["share"], "pct", most["drakes"]),
                least=num(least["share"], "pct", least["drakes"]),
            )
        )
    return {
        "lines": lines,
        "cites": ["plan"],
        "engine": {"summary": summary, "elements": rep["elements"]},
    }


def after_fight(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Their top follow-ups after a won fight (`fights.plan_facts`), as options."""
    rep = plan_facts(ctx, slots["team_id"])
    follow = rep["after_win"]
    if not follow["n"]:
        return no_data(slots["team"], "plan")
    ranked = sorted((x for x in follow["next"] if x["n"]), key=lambda x: -x["share"])
    options = [
        {
            "label": ACTION_WORDS.get(x["next"], x["next"]),
            "t": "after_fight_option",
            "x": {"share": num(x["share"], "pct", follow["n"])},
            "n": follow["n"],  # the share's base: all won fights, not this follow-up's count
        }
        for x in ranked[:TOP_OPTIONS]
    ]
    return {
        "lines": [line("after_fight", {"team": slots["team"]}, n=num(follow["n"], "count"))],
        "options": options,
        "cites": ["plan"],
        "engine": follow,
    }


def _trigger_key(trigger: str) -> str:
    return trigger.replace("1000", "one_thousand").replace("_10", "_ten")


def swing(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """What pros did after a swing trigger and the win chance after (`ctx.triggers`)."""
    trigger = slots["trigger"]
    rows = ctx.triggers.filter(pl.col("trigger") == trigger)
    if not rows.height:
        return no_data(TRIGGER_WORDS.get(_trigger_key(trigger), trigger), "plan")
    r = rows.row(0, named=True)
    n = int(r["n"])
    shares = sorted(
        ((k.removeprefix("share_"), v) for k, v in r.items() if k.startswith("share_") and v),
        key=lambda kv: -kv[1],
    )
    options = []
    for action, share in shares[:TOP_OPTIONS]:
        win = r.get(f"win_{action}")
        a_n = int(r.get(f"n_{action}") or 0)
        x = {"share": num(share, "pct", n)}
        if win is not None:
            x["win"] = num(win, "pct", a_n)
            x["win_n"] = num(a_n, "count")
        options.append(
            {
                "label": ACTION_WORDS.get(action, action),
                "t": "swing_option" if win is not None else "swing_option_no_win",
                "x": x,
                "n": n,  # the share's base: every game with the trigger
            }
        )
    w = {"trigger": TRIGGER_WORDS.get(_trigger_key(trigger), trigger)}
    x = {"n": num(n, "count")}
    key = "swing_no_time"
    if r.get("t_med") is not None:
        x["t"] = num(r["t_med"], "clock", n)
        key = "swing"
    return {"lines": [line(key, w, **x)], "options": options, "cites": ["plan"], "engine": r}


# ---------------------------------------------------------------- champion intents


def _side(context: dict[str, Any], slots: dict[str, str]) -> str:
    side = slots.get("side") or context.get("side")
    return side if side in ("blue", "red") else "blue"


def counters(ctx: Context, slots: dict[str, str], context: dict[str, Any]) -> Facts:
    """Top counters by lane win chance (`lanes.counter_picks`), as options."""
    champion, role = slots["champion"], slots["role"]
    rows = lanes.counter_picks(ctx, role, champion, [], None, _side(context, slots))
    subject = f"{champion} {role}"
    if not rows:
        return no_data(subject, "champions", "no_pair")
    options = [
        {
            "label": r["champion"],
            "t": "counter_option",
            "x": {"p_win": num(r["p_win"], "pct", r["n"])},
            "n": r["n"],
        }
        for r in rows[:TOP_OPTIONS]
    ]
    w = {"champion": champion, "role": role}
    return {
        "lines": [line("counters", w)],
        "options": options,
        "cites": ["champions"],
        "engine": rows,
    }


def lane_matchup(ctx: Context, slots: dict[str, str], context: dict[str, Any]) -> Facts:
    """One lane's win chance with its n (`lanes.lane_report`)."""
    side = _side(context, slots)
    rep = lanes.lane_report(ctx, slots["role"], slots["champion"], slots["champion2"], side)
    n = rep["n"]
    w = {
        "champion": slots["champion"],
        "enemy": slots["champion2"],
        "role": slots["role"],
        "side": side,
    }
    lines = [line("lane_matchup", w, p_win=num(rep["p_win"], "pct", n))]
    if rep["gd15"] is not None:
        lines.append(line("lane_matchup_gold", gold_diff=num(rep["gd15"], "gold", n)))
    if not n:
        lines.append(line("lane_model_only"))
    return {"lines": lines, "cites": ["champions"], "engine": rep}


def champion_stats(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Pick, ban, presence and win rates (`champions.champion_stats`)."""
    rep = champions.champion_stats(ctx, slots.get("patch"))
    row = next((r for r in rep["rows"] if r["champion"] == slots["champion"]), None)
    if row is None or not rep["games"]:
        return no_data(slots["champion"], "champions")
    games = rep["games"]
    w = {"champion": slots["champion"], "window": _window(slots)}
    lines = [
        line(
            "champion_stats",
            w,
            pick_rate=num(row["pick_rate"], "pct", games),
            ban_rate=num(row["ban_rate"], "pct", games),
            presence=num(row["presence"], "pct", games),
        )
    ]
    if row["win_rate"] is not None:
        lines.append(
            line(
                "champion_wins",
                wins=num(row["wins"], "games", row["picks"]),
                win_rate=num(row["win_rate"], "pct", row["picks"]),
            )
        )
    return {"lines": lines, "cites": ["champions"], "engine": {"games": games, "row": row}}


# ---------------------------------------------------------------- team picks and scores


def who_they_play(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Their most used champions by usage score, one role or the top of each (`usage`)."""
    role = slots.get("role")
    per_role = TOP_OPTIONS if role else 1
    by_role = usage.top_by_role(ctx, slots["team_id"], slots.get("patch"), per_role)
    roles = [role] if role else list(ROLES)
    rows = [(r, x) for r in roles for x in by_role.get(r, [])]
    if not rows:
        return no_data(slots["team"], "stratejaiz")
    w = {
        "team": slots["team"],
        "window": _window(slots),
        "role_words": f" at {role}" if role else " by role",
    }
    lines = [line("who_intro", w)]
    for i, (r, x) in enumerate(rows):
        if not role:
            lines.append(line("who_role", {"role": r}))
        item_w = {"champion": x["champion"], "sep": _sep(i, len(rows))}
        lines.append(
            line(
                "who_item",
                item_w,
                games=num(x["games"], "count"),
                wins=num(x["wins"], "count", x["games"]),
            )
        )
    return {"lines": lines, "cites": ["stratejaiz"], "engine": by_role}


def team_comfort(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Their signature picks: record and edge (`team_champions.signature_picks`)."""
    rows = team_champions.signature_picks(
        ctx, slots["team_id"], set(), drop_locked=False, patch=slots.get("patch")
    )[:TOP_OPTIONS]
    w = {"team": slots["team"], "window": _window(slots)}
    if not rows:
        return {"lines": [line("comfort_none", w)], "cites": ["orgs"], "engine": rows}
    lines = [line("comfort_intro", w)]
    for i, r in enumerate(rows):
        lines.append(
            line(
                "comfort_item",
                {"champion": r["champion"], "sep": _sep(i, len(rows))},
                wins=num(r["wins"], "games", r["picks"]),
                edge=num(r["edge"], "pts", r["picks"]),
            )
        )
    return {"lines": lines, "cites": ["orgs"], "engine": rows}


def draft_chance(ctx: Context, slots: dict[str, str], context: dict[str, Any]) -> Facts:
    """The draft chance for the picks on screen (`draft_analysis.draft_score`); with no picks,
    the team start (`team_start`)."""
    our, their = slots["team_id"], slots["opp_id"]
    side = _side(context, slots)
    ours = [p for p in context.get("ours") or [] if p.get("champion")]
    theirs = [p for p in context.get("theirs") or [] if p.get("champion")]
    w = {"team": slots["team"], "opp": slots["opp"], "side": side}
    note = None if slots.get("side") or context.get("side") else "Using blue side (no side given)"
    if not ours and not theirs:
        ts = team_start(ctx, our, their, side)
        lines = [line("draft_start", w, start=num(ts["start"], "pct")), line("draft_no_picks")]
        return {"lines": lines, "cites": ["open"], "note": note, "engine": ts}
    rep = draft_score(ctx, our, their, side, ours, theirs, [], context.get("patch"), answers=False)
    o = rep["overall"]
    # The lane edge rests on the counted lanes; its n is the thinnest basis among them.
    basis = [
        r["lane"]["basis_games"]
        for r in rep["roles"]
        if r["lane"] and r["lane"]["counted"] and r["lane"]["basis_games"] is not None
    ]
    lines = [
        line("draft_chance", w, win=num(o["win_chance"], "pct"), start=num(o["start_wp"], "pct"))
    ]
    if o["n_lanes"]:
        lines.append(
            line(
                "draft_lanes",
                n_lanes=num(o["n_lanes"], "count"),
                n_shown=num(o["n_lanes_shown"], "count"),
                edge=num(o["lane_edge"], "pts", min(basis) if basis else None),
            )
        )
    else:
        lines.append(line("draft_no_lanes"))
    return {
        "lines": lines,
        "cites": ["open"],
        "note": note,
        "engine": {"overall": o, "basis": basis},
    }


def _area_value(area: dict[str, Any], key: str, value: float) -> dict[str, Any]:
    unit, fmt = AREA_UNITS[key]
    return num(value, unit, area["n"], fmt)


def _score_facts(rep: dict[str, Any]) -> dict[str, Any]:
    return {"overall": rep["overall"], "games": rep["games"], "areas": rep["areas"]}


def team_score(ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """Area percentiles and the overall score (`scorecard.scorecard`)."""
    rep = scorecard.scorecard(ctx, slots["team_id"])
    w = {"team": slots["team"]}
    area_key = AREA_KEYS.get(slots.get("area", ""), slots.get("area"))
    if area_key:
        a = next((x for x in rep["areas"] if x["key"] == area_key), None)
        if a is None or a["percentile"] is None:
            return no_data(slots["team"], "stratejaiz")
        aw = {**w, "label": a["label"].lower(), "value_words": AREA_VALUE_WORDS[area_key]}
        x = {
            "pct": num(a["percentile"], "count", a["n"], "ordinal"),
            "value": _area_value(a, area_key, a["value"]),
        }
        if a.get("league") is not None:
            x["league"] = _area_value(a, area_key, a["league"])
            return {
                "lines": [line("score_one", aw, **x)],
                "cites": ["stratejaiz"],
                "engine": _score_facts(rep),
            }
        return {
            "lines": [line("score_one_no_league", aw, **x)],
            "cites": ["stratejaiz"],
            "engine": _score_facts(rep),
        }
    if rep["overall"] is None:
        return no_data(slots["team"], "stratejaiz")
    lines = [
        line("score_overall", w, overall=num(rep["overall"], "count", rep["games"], "ordinal"))
    ]
    areas = rep["areas"]
    for i, a in enumerate(areas):
        aw = {
            "label": a["label"],
            "sep": _sep(i, len(areas)),
            "value_words": AREA_VALUE_WORDS[a["key"]],
        }
        if a["percentile"] is None:
            lines.append(line("score_area_none", aw))
            continue
        lines.append(
            line(
                "score_area",
                aw,
                pct=num(a["percentile"], "count", a["n"], "ordinal"),
                value=_area_value(a, a["key"], a["value"]),
            )
        )
    return {"lines": lines, "cites": ["stratejaiz"], "engine": _score_facts(rep)}


# ---------------------------------------------------------------- static intents


def explain_formula(_ctx: Context, slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """One plain definition and a link to the Settings formula library; no numbers."""
    definition = FORMULAS.get(slots["metric"])
    if definition is None:
        return no_data(slots["metric"], "settings")
    return {"lines": [line("explain", {"definition": definition})], "cites": ["settings"]}


def help_(_ctx: Context, _slots: dict[str, str], _: dict[str, Any]) -> Facts:
    """What Ask can answer, as clickable example questions."""
    return {"lines": [line("help")], "suggestions": list(HELP_EXAMPLES)}


HANDLERS: dict[str, Callable[[Context, dict[str, str], dict[str, Any]], Facts]] = {
    "team_record": team_record,
    "side_record": side_record,
    "head_to_head": head_to_head,
    "first_objective": first_objective,
    "objective_timing": objective_timing,
    "dragon_elements": dragon_elements,
    "after_fight": after_fight,
    "swing": swing,
    "counters": counters,
    "lane_matchup": lane_matchup,
    "champion_stats": champion_stats,
    "who_they_play": who_they_play,
    "team_comfort": team_comfort,
    "draft_chance": draft_chance,
    "team_score": team_score,
    "explain_formula": explain_formula,
    "help": help_,
}


def answer_facts(
    ctx: Context, intent: str, slots: dict[str, str], context: dict[str, Any]
) -> Facts:
    """Run the intent's handler; an engine "nothing in this window" error becomes a no-data
    answer, any other engine error goes up to the API's error envelope."""
    try:
        return HANDLERS[intent](ctx, slots, context)
    except AdviceError as exc:
        if exc.code not in NO_DATA_CODES:
            raise
        subject = slots.get("team") or slots.get("champion") or NO_DATA_SUBJECT
        if intent in ("head_to_head", "draft_chance"):
            subject = f"{slots['team']} against {slots['opp']}"
        if slots.get("patch") or (intent == "draft_chance" and context.get("patch")):
            subject += f" on patch {slots.get('patch') or context.get('patch')}"
        return no_data(subject, INTENT_CITES.get(intent, "stratejaiz"))
