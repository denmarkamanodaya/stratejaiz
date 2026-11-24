"""Draft coach (D-127, docs/design/match-v2-open-mock.html). Pure over the context.

Walks the ten picks in pro order and answers, at every step, from data only:

- our turn: the best options for an open role, each scored by re-running the draft score with
  the pick added (win-chance change), with its reason (beats their pick, our comfort, or takes
  away their favourite) and how this opponent usually answers it (draft_responses);
- their turn: their usual champions for open roles (share of their games), the cost to us if
  they take it and our reply; how they answer our latest picks (their own next picks after
  facing them, and their pool champions that win the lane, 10+ games of the pairing);
- drift: their last pick was rare for them (under DRIFT_SHARE of their games in that role's full
  record, not only their top picks).

Who picks first is its own input (`first_pick`, default blue): since 2026 the side and the first
pick are separate choices, and red picked first in 54% of season-16 drafts (audit H5). The order
and the step labels (B1 / R1 ...) follow the first picker.

Numbers come from existing tables (usage scores, lane matchups, draft score) and the new
draft_responses table; sentences are fixed templates (hard rule 3) and read as options (rule 11).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.advise.draft_analysis import draft_score as _draft_score
from stratejaiz.advise.orgs import org_report
from stratejaiz.advise.team_champions import team_records
from stratejaiz.advise.usage import scored, top_by_role

LANE_MIN_N = 10  # a lane pairing counts with 10+ games (same rule as the draft score)
DRIFT_SHARE = 0.10
OPTIONS = 3
PER_ROLE = 3
RESPONSES = 3

# Pro pick order by who picks first: 1, 2, 2, 1, 1, 2, 2, 1, 1, 2 (B1, R1, R2, B2 ... when blue
# picks first; R1, B1, B2, R2 ... when red does).
FIRST_ORDER = (True, False, False, True, True, False, False, True, True, False)


_SCORES: dict[str, dict[str, Any]] = {}


def draft_score(ctx: Context, *args: Any) -> dict[str, Any]:
    """The draft score, memoised for the length of one coach call (same inputs, same result)."""
    key = repr(args)
    if key not in _SCORES:
        _SCORES[key] = _draft_score(ctx, *args, None, False)  # win chance only
    return _SCORES[key]


def _other(side: str) -> str:
    return "red" if side == "blue" else "blue"


def sides_for(first_pick: str = "blue") -> list[str]:
    """Which side picks at each of the ten steps when `first_pick` picks first."""
    return [first_pick if first else _other(first_pick) for first in FIRST_ORDER]


def order_for(side: str, first_pick: str = "blue") -> list[str]:
    """Who picks at each of the ten steps, as 'ours' or 'theirs', for our side."""
    return ["ours" if s == side else "theirs" for s in sides_for(first_pick)]


def step_labels(first_pick: str = "blue") -> list[str]:
    """B1 / R1 ... for the ten steps, numbered per side in pick order."""
    count = {"blue": 0, "red": 0}
    out = []
    for s in sides_for(first_pick):
        count[s] += 1
        out.append(f"{s[0].upper()}{count[s]}")
    return out


def _wc(score: dict[str, Any]) -> float:
    return float(score["overall"]["win_chance"])


def _lane(ctx: Context, role: str, champion: str, enemy: str) -> dict[str, Any] | None:
    """Lane record of `champion` into `enemy` in `role` (shrunk), counted at 10+ games."""
    m = ctx.table("matchups").filter(
        pl.col("role") == role, pl.col("champion") == champion, pl.col("enemy") == enemy
    )
    if not m.height or int(m["n"][0]) < LANE_MIN_N:
        return None
    return {"p": round(float(m["wr_shrunk"][0]), 4), "n": int(m["n"][0])}


def _best_answer(ctx: Context, role: str, enemy: str, used: set[str]) -> dict[str, Any] | None:
    """Our best lane answer into `enemy` (highest shrunk lane record, 10+ games, not taken)."""
    m = (
        ctx.table("matchups")
        .filter(pl.col("role") == role, pl.col("enemy") == enemy, pl.col("n") >= LANE_MIN_N)
        .filter(~pl.col("champion").is_in(sorted(used)))
        .sort("wr_shrunk", descending=True)
        .head(1)
    )
    if not m.height or float(m["wr_shrunk"][0]) <= 0.5:
        return None
    return {
        "champion": m["champion"][0],
        "p": round(float(m["wr_shrunk"][0]), 4),
        "n": int(m["n"][0]),
    }


def _reply(
    ctx: Context, role: str, enemy: str, ours: dict[str, str], used: set[str]
) -> dict[str, Any]:
    """Our side of `enemy`'s lane: the lane we already have there, or our best answer."""
    mine = ours.get(role)
    if mine:
        lane = _lane(ctx, role, mine, enemy)
        return {
            "kind": "holds",
            "champion": mine,
            "p": lane["p"] if lane else None,
            "n": lane["n"] if lane else 0,
        }
    ans = _best_answer(ctx, role, enemy, used)
    if ans:
        return {"kind": "answer", **ans}
    return {"kind": "none", "champion": None, "p": None, "n": 0}


def _responses(ctx: Context, team: str, champion: str, used: set[str]) -> dict[str, Any]:
    """What `team` picked next after facing `champion` (their own drafts)."""
    r = ctx.table("draft_responses").filter(
        pl.col("team_id") == team, pl.col("opp_champion") == champion
    )
    faced = int(r["n"][0]) if r.height else 0
    rows = [
        {
            "champion": x["champion"],
            "picks": int(x["picks"]),
            "n": int(x["n"]),
            "low_data": int(x["n"]) < LANE_MIN_N,
        }
        for x in r.sort("picks", descending=True).to_dicts()
        if x["champion"] not in used
    ][:RESPONSES]
    return {"faced": faced, "rows": rows}


def _role_of(ctx: Context, champion: str) -> str:
    base = ctx.table("champ_role_baseline").filter(pl.col("champion") == champion)
    return str(base.sort("n", descending=True)["role"][0]) if base.height else "mid"


def _pool_counters(
    ctx: Context, team: str, champion: str, role: str, used: set[str], patch: str | None
) -> list[dict[str, Any]]:
    """Their champions in `role` with a winning lane record into `champion` (10+ games)."""
    pool = ctx.table("team_role_champions").filter(
        pl.col("team_id") == team, pl.col("role") == role
    )
    if patch:
        pool = pool.filter(pl.col("patch") == patch)
    names = sorted(set(pool["champion"].to_list()) - used)
    if not names:
        return []
    m = (
        ctx.table("matchups")
        .filter(
            pl.col("role") == role,
            pl.col("enemy") == champion,
            pl.col("champion").is_in(names),
            pl.col("n") >= LANE_MIN_N,
            pl.col("wr_shrunk") > 0.5,
        )
        .sort("wr_shrunk", descending=True)
        .head(RESPONSES)
    )
    recs = {
        r["champion"]: r
        for r in team_records(ctx, patch).filter(pl.col("team_id") == team).to_dicts()
    }
    out = []
    for r in m.to_dicts():
        rec = recs.get(r["champion"])
        out.append(
            {
                "champion": r["champion"],
                "p": round(float(r["wr_shrunk"]), 4),
                "n": int(r["n"]),
                "record": f"{int(rec['wins'])}/{int(rec['picks'])}" if rec else None,
            }
        )
    return out


def _their_usual(
    ctx: Context,
    team: str,
    patch: str | None,
    open_roles: list[str],
    used: set[str],
    per_role: int | None = PER_ROLE,
) -> list[dict[str, Any]]:
    """Their usual champions for open roles (top `per_role` by usage score; None = the role's
    full record), with the share of their games on each."""
    games = int(org_report(ctx, team, patch)["record"]["games"]) or 1
    rows = scored(ctx, team, patch)
    out = []
    for role in open_roles:
        in_role = [r for r in rows if r["role"] == role]
        for r in in_role if per_role is None else in_role[:per_role]:
            if r["champion"] in used or not r["games"]:
                continue
            out.append(
                {
                    "champion": r["champion"],
                    "role": role,
                    "games": int(r["games"]),
                    "wins": int(r["wins"]),
                    "share": round(int(r["games"]) / games, 4),
                }
            )
    return sorted(out, key=lambda x: -x["share"])


def _likely(ctx: Context, team: str, patch: str | None, role: str, used: set[str]) -> str | None:
    """The team's most-played champion in `role` that is still available (D-131: most games, then
    wins, then usage score; the same rule as "Who they play")."""
    rows = sorted(
        (
            r
            for r in top_by_role(ctx, team, patch, 50)[role]
            if r["champion"] not in used and r["games"]
        ),
        key=lambda r: (-r["games"], -r["wins"], -r["score"]),
    )
    return str(rows[0]["champion"]) if rows else None


def _delta(
    ctx: Context,
    match: tuple[str, str, str, list[list[str]], str | None],
    comps: tuple[list[dict[str, str]], list[dict[str, str]]],
    add: dict[str, str],
    who: str,
    opposite: str | None,
) -> float:
    """Win-chance change of adding `add` for `who`. A lane only counts when both sides have a pick,
    so when the other side has no pick in that role yet, both scores use their likely pick there
    (`opposite`): the change then reads "against their usual champion in that lane"."""
    our_team, their_team, side, series, patch = match
    ours, theirs = comps
    role = add["role"]
    other = {"role": role, "champion": opposite} if opposite else None
    if who == "ours":
        t0 = [*theirs, other] if other and role not in {p["role"] for p in theirs} else theirs
        before = draft_score(ctx, our_team, their_team, side, ours, t0, series, patch)
        after = draft_score(ctx, our_team, their_team, side, [*ours, add], t0, series, patch)
    else:
        o0 = [*ours, other] if other and role not in {p["role"] for p in ours} else ours
        before = draft_score(ctx, our_team, their_team, side, o0, theirs, series, patch)
        after = draft_score(ctx, our_team, their_team, side, o0, [*theirs, add], series, patch)
    return round(_wc(after) - _wc(before), 4)


def _blended_lane(
    ctx: Context,
    match: tuple[str, str, str, list[list[str]], str | None],
    comps: tuple[list[dict[str, str]], list[dict[str, str]]],
    add: dict[str, str],
) -> dict[str, Any] | None:
    """Our lane in `add`'s role once they pick it, as the draft score counts it (pro matchup games
    blended with both players' form, D-109): the same number the points come from."""
    our_team, their_team, side, series, patch = match
    s = draft_score(ctx, our_team, their_team, side, comps[0], [*comps[1], add], series, patch)
    row = next((r for r in s["roles"] if r["role"] == add["role"]), None)
    lane = row["lane"] if row else None
    if not lane or not lane["counted"]:
        return None
    return {"p": round(float(lane["p_win"]), 4), "n": int(lane["basis_games"])}


def _their_delta(
    ctx: Context,
    match: tuple[str, str, str, list[list[str]], str | None],
    comps: tuple[list[dict[str, str]], list[dict[str, str]]],
    row: dict[str, Any],
    ours_by: dict[str, str],
    used: set[str],
    our_team: str,
) -> float | None:
    """Our win-chance change if they pick `row` (None when they already hold that role)."""
    role = row["role"]
    if role in {p["role"] for p in comps[1]}:
        return None
    add = {"role": role, "champion": row["champion"]}
    if role in ours_by:  # our pick already faces it: show the same lane the points use
        lane = _blended_lane(ctx, match, comps, add)
        row["reply"] = {
            "kind": "holds",
            "champion": ours_by[role],
            "p": lane["p"] if lane else None,
            "n": lane["n"] if lane else 0,
            "blended": True,
        }
    vs = None if role in ours_by else _likely(ctx, our_team, None, role, used | {row["champion"]})
    return _delta(ctx, match, comps, add, "theirs", vs)


def draft_coach(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    sequence: list[dict[str, str]],
    series_picks: list[list[str]],
    patch: str | None,
    first_pick: str = "blue",
) -> dict[str, Any]:
    """Coach for the current step. `sequence` = picks so far in pro order:
    {who: 'ours'|'theirs', champion, role}; `first_pick` = the side that picks first."""
    _SCORES.clear()
    order = order_for(side, first_pick)
    labels = step_labels(first_pick)
    for i, p in enumerate(sequence):
        ctx.check_champion(p["champion"])
        if i >= len(order) or p["who"] != order[i]:
            raise AdviceError("BAD_SEQUENCE", f"pick {i + 1} is not {p['who']}'s turn")
    ours = [{"role": p["role"], "champion": p["champion"]} for p in sequence if p["who"] == "ours"]
    theirs = [
        {"role": p["role"], "champion": p["champion"]} for p in sequence if p["who"] == "theirs"
    ]
    base = draft_score(ctx, our_team, their_team, side, ours, theirs, series_picks, patch)
    wc = _wc(base)
    used = {p["champion"] for p in sequence} | {c for g in series_picks for c in g}
    ours_by = {p["role"]: p["champion"] for p in ours}
    theirs_by = {p["role"]: p["champion"] for p in theirs}
    step = len(sequence)
    out: dict[str, Any] = {
        "step": step,
        "label": labels[step] if step < 10 else "done",
        "who": order[step] if step < 10 else None,
        "order": order,
        "labels": labels,
        "first_pick": first_pick,
        "win_chance": wc,
        "start_wp": float(base["overall"]["start_wp"]),
        "side_wp": base["overall"].get("side_wp"),
        "start_teams": base["overall"].get("teams", []),
        "start_steps": base["overall"].get("start_steps", []),
        "their_view": base["overall"].get("their_view"),
        "start_terms": base["overall"].get("start_terms"),
        "start_swapped": base["overall"].get("start_swapped"),
        "start_coverage": base["overall"].get("start_coverage"),
        "options": [],
        "threats": [],
        "usual": [],
        "answers": [],
        "drift": None,
    }
    if step >= 10:
        return out
    if order[step] == "ours":
        out["options"] = _our_options(
            ctx, our_team, their_team, side, (ours, theirs), used, series_picks, patch, step
        )
        open_t = [r for r in ROLES if r not in theirs_by]
        for t in _their_usual(ctx, their_team, patch, open_t, used)[:2]:
            out["threats"].append(
                {**t, "reply": _reply(ctx, t["role"], t["champion"], ours_by, used)}
            )
    else:
        open_t = [r for r in ROLES if r not in theirs_by]
        usual = []
        match = (our_team, their_team, side, series_picks, patch)
        for u in _their_usual(ctx, their_team, patch, open_t, used):
            row = {**u, "reply": _reply(ctx, u["role"], u["champion"], ours_by, used)}
            row["delta"] = _their_delta(ctx, match, (ours, theirs), row, ours_by, used, our_team)
            row["vs"] = ours_by.get(u["role"]) or _likely(
                ctx, our_team, None, u["role"], used | {u["champion"]}
            )
            row["rare"] = u["share"] < DRIFT_SHARE
            usual.append(row)
        out["usual"] = usual
        k = step - 1
        while k >= 0 and order[k] == "theirs":
            k -= 1
        fresh = []
        while k >= 0 and order[k] == "ours":
            fresh.insert(0, sequence[k])
            k -= 1
        for f in fresh:
            resp = _responses(ctx, their_team, f["champion"], used)
            pool = _pool_counters(ctx, their_team, f["champion"], f["role"], used, patch)
            for row in resp["rows"]:
                row["role"] = _role_of(ctx, row["champion"])
                row["reply"] = _reply(ctx, row["role"], row["champion"], ours_by, used)
                row["delta"] = _their_delta(
                    ctx, match, (ours, theirs), row, ours_by, used, our_team
                )
            for row in pool:
                row["role"] = f["role"]
                row["reply"] = _reply(ctx, f["role"], row["champion"], ours_by, used)
                row["delta"] = _their_delta(
                    ctx, match, (ours, theirs), row, ours_by, used, our_team
                )
            out["answers"].append(
                {
                    "to": f["champion"],
                    "role": f["role"],
                    "faced": resp["faced"],
                    "responses": resp["rows"],
                    "pool": pool,
                }
            )
    last = sequence[-1] if sequence else None
    if last and last["who"] == "theirs":
        # The role's full record, so a regular pick outside their top three is not "rare" (H4).
        usual_all = _their_usual(ctx, their_team, patch, [last["role"]], set(), per_role=None)
        mine = next((u for u in usual_all if u["champion"] == last["champion"]), None)
        share = mine["share"] if mine else 0.0
        if share < DRIFT_SHARE:
            top = next((u for u in usual_all if u["champion"] != last["champion"]), None)
            out["drift"] = {
                "champion": last["champion"],
                "role": last["role"],
                "share": share,
                "games": mine["games"] if mine else 0,
                "usual": top["champion"] if top else None,
            }
    return out


def _our_options(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    comps: tuple[list[dict[str, str]], list[dict[str, str]]],
    used: set[str],
    series_picks: list[list[str]],
    patch: str | None,
    step: int,
) -> list[dict[str, Any]]:
    """Candidates for our pick, each scored by the win-chance change if we take it."""
    ours, theirs = comps
    ours_by = {p["role"] for p in ours}
    theirs_by = {p["role"]: p["champion"] for p in theirs}
    open_roles = [r for r in ROLES if r not in ours_by]
    cands: dict[str, dict[str, Any]] = {}
    for role in open_roles:
        enemy = theirs_by.get(role)
        if enemy:
            ans = _best_answer(ctx, role, enemy, used)
            if ans:
                cands.setdefault(
                    ans["champion"],
                    {
                        "champion": ans["champion"],
                        "role": role,
                        "reason": "beats",
                        "vs": enemy,
                        "p": ans["p"],
                        "n": ans["n"],
                    },
                )
        for r in top_by_role(ctx, our_team, None, 2)[role]:
            if r["champion"] not in used and r["games"]:
                cands.setdefault(
                    r["champion"],
                    {
                        "champion": r["champion"],
                        "role": role,
                        "reason": "comfort",
                        "games": int(r["games"]),
                        "wins": int(r["wins"]),
                    },
                )
    if step == 0:
        games = int(org_report(ctx, their_team, patch)["record"]["games"]) or 1
        best = sorted(
            (
                u
                for rows in top_by_role(ctx, their_team, patch, 1).values()
                for u in rows
                if u["games"]
            ),
            key=lambda u: -int(u["games"]),
        )
        for u in best[:1]:
            if u["champion"] not in used and u["role"] in open_roles:
                cands[u["champion"]] = {
                    "champion": u["champion"],
                    "role": u["role"],
                    "reason": "deny",
                    "share": round(int(u["games"]) / games, 4),
                    "games": int(u["games"]),
                }
    scored = []
    match = (our_team, their_team, side, series_picks, patch)
    for c in cands.values():
        add = {"role": c["role"], "champion": c["champion"]}
        vs = (
            None
            if c["role"] in theirs_by
            else _likely(ctx, their_team, patch, c["role"], used | {c["champion"]})
        )
        d = _delta(ctx, match, (ours, theirs), add, "ours", vs)
        resp = _responses(ctx, their_team, c["champion"], used | {c["champion"]})
        scored.append(
            {
                **c,
                "delta": d,
                "vs_champion": theirs_by.get(c["role"]) or vs,
                "their_answer": resp["rows"][0] if resp["rows"] else None,
                "faced": resp["faced"],
            }
        )
    scored.sort(key=lambda x: -x["delta"])
    return scored[:OPTIONS]
