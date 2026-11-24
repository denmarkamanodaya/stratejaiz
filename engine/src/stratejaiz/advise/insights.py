"""Ranked insights (D-122, docs/design/storytelling-mock.html). Pure over the context.

Every page tells its story with the few findings that are unusual *and* well supported. Each
existing report (identity, comfort picks, dragons, Herald, Baron, fights, wards, players,
lanes, decisions) becomes candidate insights with a value, a baseline and a sample size:

    effect     = |value - baseline| / scale
    confidence = n / (n + K)            (K = the central shrinkage setting, D-108)
    score      = effect x confidence

Scale: shares and win rates use a fixed 10 points (a 10-point gap = effect 1), so tiny shares
cannot look huge; per-game and per-minute numbers use their baseline (relative gap).
The top findings form the story layer; the rest are the quiet line. Low-data findings
(n < 10) are flagged and rank lower, never hidden (hard rule 4). Sentences are fixed templates
filled with engine numbers (rule 3) and read as options (rule 11).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.bench import player_duels
from stratejaiz.advise.certainty import SHARE_SCALE, certify, merge_by_champion
from stratejaiz.advise.context import ROLES, Context
from stratejaiz.advise.dragons import dragons_report
from stratejaiz.advise.fights import fights_report
from stratejaiz.advise.receipt import with_receipts
from stratejaiz.advise.snowball import league as snowball_league
from stratejaiz.advise.snowball import parts as snowball_parts
from stratejaiz.advise.team_champions import signature_picks
from stratejaiz.advise.thesis import thesis
from stratejaiz.stats.vision import LEAGUE

LOW_DATA_N = 10
STORY_SIZE = 5
MAX_PER_KIND = 2
MIN_HERALD_SHARE = 0.15  # Herald lanes they rarely use are not a habit worth a card

ROLE_WORD = {
    "top": "top laner",
    "jungle": "jungler",
    "mid": "mid laner",
    "bot": "bot laner",
    "support": "support",
}
LANE_WORD = {"top": "top", "jungle": "the jungle", "mid": "mid", "bot": "bot", "support": "bot"}
METRIC_WORD = {
    "cs": "CS per minute",
    "gold": "gold per minute",
    "damage": "damage per minute",
    "vision": "vision per minute",
    "kp": "kill participation",
    "deaths": "deaths per game",
}
SHARE_METRICS = {"kp"}
ACTION_WORD = {
    "dragon": "take dragon",
    "baron": "take Baron",
    "herald": "take Rift Herald",
    "grubs": "take void grubs",
    "tower_top": "plates or tower top",
    "tower_mid": "plates or tower mid",
    "tower_bot": "plates or tower bot",
    "reset_farm": "reset and farm",
    "skirmish": "win a skirmish",
}
METHOD = {
    "comfort": "Team record pulled toward the champion's average (as if 10 extra average "
    "games); comfort = 10+ games, well above other teams. The interval and the clear / maybe "
    "test use the raw record.",
    "identity": "Lead conversion: share of games won after leading by 2,000+ gold at 15:00, out "
    "of the games they led. Comeback: share won after trailing by 2,000+, out of the games they "
    "trailed. League = all teams' games pooled.",
    "dragon": "Share of each element's drakes they take in their games (50% = even). Fight for "
    "and give up follow the Settings lines. Soul element = third drake; soul = first team to "
    "four drakes.",
    "herald": "An Eye of the Herald leaving the inventory outside base = Herald released; "
    "the lane comes from where it happened.",
    "baron": "What a team takes in the 3 minutes after Baron, against every Baron in the data.",
    "fights": "3+ kills chained within 15 s; won = more kills than deaths. League = 50%.",
    "wards": "Control wards placed outside base (one is used up when placed), per game, by "
    "the player's role.",
    "player": "End-of-game numbers per minute (CS, gold, total damage, vision), kill "
    "participation and deaths per game, against the role average.",
    "lane": "Matchup games from the lane model blended with both players' form; counted at "
    "10+ games of basis. Favoured or behind is against the side's even lane (a mirror lane).",
    "decision": "Expectimax over their habitual replies; Δ = win-chance change in similar pro "
    "states, assuming the take succeeds.",
    "window": "Minutes where one comp reaches more item and level-6 power spikes (median "
    "timings per champion).",
}


def pct(p: float | None, digits: int = 0) -> str:
    """A share as a percentage string (n/a when missing)."""
    return "n/a" if p is None else f"{p * 100:.{digits}f}%"


def score_of(
    value: float, baseline: float, n: int | None, k: float, scale: float | None = None
) -> dict[str, float]:
    """Effect, confidence and score of one finding (see the module docstring)."""
    s = scale if scale else max(abs(baseline), 1e-9)
    effect = abs(value - baseline) / s
    conf = 1.0 if n is None else n / (n + k)
    return {
        "effect": round(effect, 4),
        "confidence": round(conf, 4),
        "score": round(effect * conf, 4),
    }


def _ev(title: str, cols: list[str], rows: list[list[str]], method: str) -> dict[str, Any]:
    return {"title": title, "cols": cols, "rows": rows, "method": METHOD[method]}


def _insight(
    kind: str,
    tone: str,
    category: str,
    big: str,
    headline: str,
    nums: tuple[float, float, str, int | None],
    k: float,
    evidence: dict[str, Any],
    scale: float | None = None,
) -> dict[str, Any]:
    value, baseline, base_label, n = nums
    return {
        "id": f"{kind}:{headline[:40]}",
        "kind": kind,
        "tone": tone,
        "category": category,
        "big": big,
        "headline": headline,
        "value": round(value, 4),
        "baseline": round(baseline, 4),
        "base_label": base_label,
        "n": n,
        "low_data": n is not None and n < LOW_DATA_N,
        **score_of(value, baseline, n, k, scale),
        "evidence": evidence,
    }


def _comfort(ctx: Context, team: str, k: float) -> list[dict[str, Any]]:
    sig = signature_picks(ctx, team, set(), drop_locked=False)
    sig = [s for s in sig if s["picks"] >= LOW_DATA_N]
    rows = [
        [
            s["champion"],
            f"{s['wins']}/{s['picks']}",
            pct(s["shrunk_wr"]),
            pct(s["base_wr"]),
            str(s["picks"]),
        ]
        for s in sig
    ]
    ev = _ev(
        "Signature picks", ["Champion", "Record", "Shrunk win", "Other teams", "n"], rows, "comfort"
    )
    out = []
    for s in sig[:2]:
        c, mine, base = s["champion"], pct(s["shrunk_wr"]), pct(s["base_wr"])
        out.append(
            {
                **_insight(
                    "comfort",
                    "them",
                    "Comfort pick",
                    f"{s['wins']}/{s['picks']}",
                    f"Their {c} wins more than other teams' {c}: {mine} vs {base}.",
                    (s["shrunk_wr"], s["base_wr"], f"other teams {base}", s["picks"]),
                    k,
                    ev,
                    SHARE_SCALE,
                ),
                "champion": c,
                # Interval and test on the raw record; the shrunk rate stays the shown value (M4).
                "test_rate": s["wins"] / s["picks"],
            }
        )
    return out


def _identity(ctx: Context, team: str, name: str, k: float) -> list[dict[str, Any]]:
    ident = ctx.table("team_identity")
    row = ident.filter(pl.col("team_id") == team)
    if not row.height:
        return []
    # n = games led (or trailed) at 15:00, the rate's own denominator (H3); the league rate is
    # pooled over every team's games (M3); a missing rate means no card (H2).
    mine, league = snowball_parts(row.row(0, named=True)), snowball_league(ident)
    lead, back = mine["lead"], mine["behind"]
    ev = _ev(
        "Leads and comebacks",
        ["Measure", name, "League", "n"],
        [
            [label, pct(p["rate"]) if p else "n/a", pct(league[kind]), str(p["n"] if p else 0)]
            for kind, label, p in (("lead", "Leads converted", lead), ("behind", "Comebacks", back))
        ],
        "identity",
    )
    texts = {
        "lead": ("Snowball", "When {name} gets ahead they win {rate} of the time (league {lg})."),
        "behind": ("Comebacks", "From behind, {name} comes back {rate} of the time (league {lg})."),
    }
    out = []
    for kind, part in (("lead", lead), ("behind", back)):
        base = league[kind]
        if part is None or base is None:
            continue
        category, text = texts[kind]
        rate, lg = pct(part["rate"]), pct(base)
        out.append(
            _insight(
                "snowball",
                "them",
                category,
                rate,
                text.format(name=name, rate=rate, lg=lg),
                (part["rate"], base, f"league {lg}", part["n"]),
                k,
                ev,
                SHARE_SCALE,
            )
        )
    return out


def _dragons(ctx: Context, team: str, side: str, k: float) -> list[dict[str, Any]]:
    d = dragons_report(ctx, team, side)
    rows = [
        [
            e["element"],
            pct(e["share"]),
            pct(e["soul_wr"]),
            pct(e["league_soul_wr"]),
            str(e["drakes"]),
        ]
        for e in d["elements"]
    ]
    ev = _ev(
        "Dragon elements",
        ["Element", "Drakes taken", "Win with soul", "League", "n"],
        rows,
        "dragon",
    )
    out = []
    lines = ctx.settings.dragons  # the same lines as the Dragons panel (M6)
    for e in d["elements"]:
        if e["share"] is None:
            continue
        el, share = e["element"], pct(e["share"])
        stance = (
            "fight_for"
            if e["share"] >= lines.fight_for
            else "give_up"
            if e["share"] <= lines.give_up
            else "even"
        )
        text = {
            "fight_for": f"They fight for {el} drakes: {share} taken.",
            "give_up": f"They give up {el} drakes: only {share} taken.",
            "even": f"They take {share} of {el} drakes, close to even.",
        }[stance]
        card = _insight(
            "dragon",
            "them",
            "Dragons",
            share,
            text,
            (e["share"], 0.5, "even 50%", e["drakes"]),
            k,
            ev,
            SHARE_SCALE,
        )
        out.append({**card, "element": el, "stance": stance})
    h = d["herald"]
    lg = {x["lane"]: x["league_share"] for x in d["herald"]["lanes"]}
    hrows = [
        [x["lane"], pct(x["share"]), pct(lg.get(x["lane"])), str(x["drops"])] for x in h["lanes"]
    ]
    hev = _ev("Herald drops", ["Lane", "Their share", "League", "n"], hrows, "herald")
    for x in h["lanes"]:
        ok = x["drops"] and x["league_share"] and x["lane"] != "other"
        if not ok or (x["share"] or 0) < MIN_HERALD_SHARE:
            continue
        where = "in the river" if x["lane"] == "river" else x["lane"]
        share, league = pct(x["share"]), pct(x["league_share"])
        card = _insight(
            "herald",
            "them",
            "Herald",
            share,
            f"They release Herald {where} {share} of the time (league {league}).",
            (x["share"], x["league_share"], f"league {league}", h["drops"]),
            k,
            hev,
            SHARE_SCALE,
        )
        out.append({**card, "lane": x["lane"]})  # the thesis names the lane (M7)
    return out


def _fights(ctx: Context, team: str, name: str, side: str, k: float) -> list[dict[str, Any]]:
    f = fights_report(ctx, team, side)
    out = []
    w, lg = f["took"], f["league"]
    if w and lg and w["towers"] is not None and lg["towers"]:
        rows = [
            ["Towers in 3 min", str(w["towers"]), str(lg["towers"]), str(w["barons"])],
            ["Inhibitors", str(w["inhibitors"]), str(lg["inhibitors"]), str(w["barons"])],
            ["Game ended in buff", pct(w["ended_share"]), pct(lg["ended_share"]), str(w["barons"])],
        ]
        ev = _ev("Baron buff window", ["Measure", name, "League", "n"], rows, "baron")
        out.append(
            _insight(
                "baron",
                "them",
                "Baron",
                f"{w['towers']:.1f}",
                f"With Baron they take {w['towers']:.1f} towers in 3 minutes "
                f"(league {lg['towers']:.1f}).",
                (w["towers"], lg["towers"], f"league {lg['towers']:.1f}", w["barons"]),
                k,
                ev,
            )
        )
    rows = [[p["phase"], pct(p["win_share"]), str(p["wins"] + p["losses"])] for p in f["phases"]]
    ev = _ev("Teamfights", ["Phase", "Fights won", "n"], rows, "fights")
    for p in f["phases"]:
        if p["win_share"] is None:
            continue
        label = {"laning": "laning", "mid": "mid-game", "late": "late"}[p["phase"]]
        won = pct(p["win_share"])
        card = _insight(
            "fights",
            "them",
            "Teamfights",
            won,
            f"They win {won} of {label} teamfights.",
            (p["win_share"], 0.5, "even 50%", p["wins"] + p["losses"]),
            k,
            ev,
            SHARE_SCALE,
        )
        out.append({**card, "phase": p["phase"]})
    return out


def _wards(ctx: Context, team: str, name: str, k: float) -> list[dict[str, Any]]:
    t = ctx.table("ward_roles")
    lg = {
        r["role"]: r["wards"] / max(1, r["games"])
        for r in t.filter(pl.col("team_id") == LEAGUE).to_dicts()
    }
    mine = {r["role"]: r for r in t.filter(pl.col("team_id") == team).to_dicts()}
    per = {role: r["wards"] / max(1, r["games"]) for role, r in mine.items()}
    rows = [
        [
            role,
            f"{per[role]:.1f}" if role in per else "n/a",
            f"{lg.get(role, 0):.1f}",
            str(mine[role]["games"]) if role in mine else "0",
        ]
        for role in ROLES
    ]
    ev = _ev("Control wards per game", ["Role", name, "League", "n"], rows, "wards")
    out = []
    for role, v in per.items():
        b = lg.get(role)
        if not b:
            continue
        more = "more" if v >= b else "fewer"
        out.append(
            _insight(
                "wards",
                "them",
                "Vision",
                f"{v:.1f}",
                f"Their {ROLE_WORD[role]} places {more} control wards than the role: "
                f"{v:.1f} per game vs {b:.1f}.",
                (v, b, f"role {b:.1f}", int(mine[role]["games"])),
                k,
                ev,
            )
        )
    return out


def _players(
    ctx: Context, match: tuple[str, str, list, list], k: float, team: str
) -> list[dict[str, Any]]:
    duels = player_duels(ctx, *match, "all")
    out = []
    for d in duels["duels"]:
        side = d["theirs"] if team == "theirs" else d["ours"]
        if not side or not side["games"]:
            continue
        rows = [
            [METRIC_WORD[m["metric"]], str(m["value"]), str(m["role_avg"])] for m in side["metrics"]
        ]
        ev = _ev(
            f"{side['player']} ({side['champion']}) vs the role",
            ["Metric", side["player"], "Role avg"],
            rows,
            "player",
        )
        whose = "Their" if team == "theirs" else "Our"
        for m in side["metrics"]:
            if m["value"] is None or not m["role_avg"]:
                continue
            if team == "ours" and not m["better"]:
                continue  # the plan shows our edges, not our gaps
            if m["metric"] == "deaths":
                word = "fewer" if m["value"] < m["role_avg"] else "more"
            else:
                word = "more" if m["value"] >= m["role_avg"] else "less"
            out.append(
                {
                    "metric": m["metric"],
                    **_insight(
                        "player",
                        "us" if team == "ours" else "them",
                        "Player",
                        side["player"],
                        f"{whose} {ROLE_WORD[d['role']]} {side['player']}: {word} "
                        f"{METRIC_WORD[m['metric']]} than the role "
                        f"({m['value']} vs {m['role_avg']}).",
                        (m["value"], m["role_avg"], f"role {m['role_avg']}", side["games"]),
                        k,
                        ev,
                        SHARE_SCALE if m["metric"] in SHARE_METRICS else None,
                    ),
                }
            )
    return out


def _windows(w: list[dict[str, int]]) -> str:
    return (
        ", ".join(str(x["from"]) if x["from"] == x["to"] else f"{x['from']}-{x['to']}" for x in w)
        or "none"
    )


def _plan(plan: dict[str, Any], k: float) -> list[dict[str, Any]]:
    out = []
    rows = [
        [ln["role"], f"{ln['ours']} vs {ln['theirs']}", pct(ln["p_lane"]), str(ln["basis_games"])]
        for ln in plan["lanes"]
    ]
    lev = _ev("Lane estimates", ["Lane", "Matchup", "Lane win", "basis"], rows, "lane")
    even = plan.get("estimate", {}).get("p_even", 0.5)  # the side's even lane (H1)
    for ln in plan["lanes"]:
        if not ln["counted"]:
            continue
        good = ln["p_fair"] >= 0.5
        text = (
            f"{ln['ours']} is favoured into {ln['theirs']}: play through {LANE_WORD[ln['role']]}."
            if good
            else f"{ln['ours']} is behind into {ln['theirs']}: give {LANE_WORD[ln['role']]} cover."
        )
        out.append(
            _insight(
                "lane",
                "us" if good else "them",
                "Lane",
                pct(ln["p_lane"]),
                text,
                (ln["p_lane"], even, f"even lane {pct(even)}", ln["basis_games"]),
                k,
                lev,
                SHARE_SCALE / 2,
            )
        )
    for p in plan["phases"]:
        opts = p["options"]
        if len(opts) < 2:
            continue
        best, run = opts[0], opts[1]
        rows = [
            [
                ACTION_WORD.get(o["action"], o["action"]),
                f"{o['dwp'] * 100:+.1f}%",
                pct(o["share_of_similar_teams"]),
                str(o["n"]),
            ]
            for o in opts
        ]
        minute = p["decision_s"] // 60
        ev = _ev(
            f"Options at {minute}:00", ["Option", "Δ win", "Teams chose", "n"], rows, "decision"
        )
        out.append(
            _insight(
                "decision",
                "gold",
                "Decision",
                f"{best['dwp'] * 100:+.1f}%",
                f"At {minute}:00, {ACTION_WORD.get(best['action'], best['action'])} is the best "
                "option in similar pro games.",
                (best["dwp"], run["dwp"], f"runner-up {run['dwp'] * 100:+.1f}%", best["n"]),
                k,
                ev,
                SHARE_SCALE / 2,
            )
        )
    w = plan["conditions"]["windows"]
    if w["ours"]:
        ours, theirs = _windows(w["ours"]), _windows(w["theirs"])
        ev = _ev(
            "Power spike windows",
            ["Side", "Minutes"],
            [["Ours", ours], ["Theirs", theirs]],
            "window",
        )
        out.append(
            _insight(
                "window",
                "gold",
                "Timing",
                f"{ours} min",
                f"Our power window is {ours} min (theirs: {theirs}): fight for objectives then.",
                (len(w["ours"]), max(1, len(w["theirs"])), f"their windows {theirs}", None),
                k,
                ev,
                1.0,
            )
        )
    for c in plan["conditions"]["their_comfort"]:
        rec = f"{c['wins']}/{c['games']}"
        ev = _ev(
            "Their comfort picks in this draft",
            ["Champion", "Record", "Edge", "n"],
            [[c["champion"], rec, f"{c['edge'] * 100:+.0f} pts", str(c["n"])]],
            "comfort",
        )
        out.append(
            _insight(
                "comfort",
                "them",
                "Their comfort",
                rec,
                f"Their {c['champion']} is a comfort pick in this draft: respect it.",
                (c["base_wr"] + c["edge"], c["base_wr"], "other teams", c["n"]),  # M5
                k,
                ev,
                SHARE_SCALE,
            )
        )
    return out


def rank(items: list[dict[str, Any]], size: int = STORY_SIZE) -> tuple[list[dict], list[dict]]:
    """Story = the top `size` by score, at most two of one kind; the rest is the quiet line."""
    tier = {"clear": 0, None: 1, "maybe": 2}  # D-136: certain findings first, "maybe" last
    ordered = sorted(items, key=lambda i: (tier[i.get("certainty")], -i["score"], i["low_data"]))
    story: list[dict] = []
    quiet: list[dict] = []
    per_kind: dict[str, int] = {}
    for i in ordered:
        if len(story) < size and per_kind.get(i["kind"], 0) < MAX_PER_KIND:
            story.append(i)
            per_kind[i["kind"]] = per_kind.get(i["kind"], 0) + 1
        else:
            quiet.append(i)
    return story, quiet


def insights(
    ctx: Context,
    our_team: str,
    their_team: str,
    comps: tuple[list[dict[str, str]], list[dict[str, str]]],
    side: str,
    scope: str,
    plan: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ranked insights for the Opponent page (`opponent`) or the Game plan (`plan`)."""
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    k = float(ctx.settings.usage.prior_games)
    name = ctx.team_names.get(their_team, their_team)
    match = (our_team, their_team, comps[0], comps[1])
    if scope == "heroes":
        from stratejaiz.advise.hero_insights import hero_cards  # avoids a circular import

        cards = hero_cards(ctx, their_team, name, k, _comfort(ctx, their_team, k))
        items = merge_by_champion(
            certify(with_receipts(ctx, their_team, cards), ctx.settings.insights.fdr_q)
        )
        headline = f"{name}'s heroes"
        lead = f"Champion habits of {name}, from their own games."
        story, quiet = rank(items)
        return {"scope": scope, "headline": headline, "lead": lead, "story": story, "quiet": quiet}
    if scope == "opponent":
        their_side = "red" if side == "blue" else "blue"
        items = (
            _identity(ctx, their_team, name, k)
            + _dragons(ctx, their_team, their_side, k)
            + _fights(ctx, their_team, name, their_side, k)
            + _wards(ctx, their_team, name, k)
            + _players(ctx, match, k, "theirs")
        )
        t = ctx.table("teams").filter(pl.col("team_id") == their_team)
        games, wins = (int(t["games"][0]), int(t["wins"][0])) if t.height else (0, 0)
        headline = f"Scouting {name}"
        lead = f"{name} won {wins} of {games} games ({pct(wins / games if games else None)})."
        items = certify(with_receipts(ctx, their_team, items), ctx.settings.insights.fdr_q)
        story, quiet = rank(items)
        out = {"scope": scope, "headline": headline, "lead": lead, "story": story, "quiet": quiet}
        return {**out, "thesis": thesis(name, items)}
    else:
        items = _plan(plan or {}, k) + _players(ctx, match, k, "ours")
        est = (plan or {}).get("estimate", {})
        headline = "How we win this game"
        lead = (
            f"Draft win chance {pct(est.get('wp'), 1)}: start {pct(est.get('start_wp'), 1)} "
            "(side and both teams' records) plus our lane edge."
        )
    story, quiet = rank(items)
    return {"scope": scope, "headline": headline, "lead": lead, "story": story, "quiet": quiet}
