"""Draft story layer (D-124, docs/design/draft-story-mock.html). Pure over the context.

The Draft zone tells one story per draft phase. Each phase asks one question (what to ban, what to
take, where the risk is) and the candidate findings come from reports the engine already has:
the live draft score (lanes, comfort, answers, their comfort picks, off-role picks), the opponent's
playbook (their usual champions per role, their bans) and the Fearless locks. Findings are ranked
with the same rule as every story layer (insights.score_of): effect x n / (n + K). Sentences are
fixed templates filled with engine numbers (hard rule 3); actions read as options (rule 11).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import Context
from stratejaiz.advise.draft_analysis import draft_score, playbook
from stratejaiz.advise.insights import LOW_DATA_N, SHARE_SCALE, pct, rank, score_of

PHASES = ("ban1", "pick1", "ban2", "pick2", "done")
PHASE_LABEL = {
    "ban1": "Ban phase 1",
    "pick1": "Pick phase 1",
    "ban2": "Ban phase 2",
    "pick2": "Pick phase 2",
    "done": "Draft done",
}
# Which kinds of finding answer each phase's question.
PHASE_KINDS = {
    "ban1": {"ban", "protect", "their_ban"},
    "pick1": {"answer", "their_comfort", "comfort", "offrole", "lane_edge"},
    "ban2": {"ban", "lane_risk", "coverage", "answer"},
    "pick2": {"answer", "lane_risk", "comfort", "offrole"},
    "done": {"lane_edge", "lane_risk", "comfort", "their_comfort", "offrole", "coverage"},
}
LEAD = {
    "ban1": "Their best open champions and the answers we want to keep.",
    "pick1": "Answers to what they show, our comfort picks, and their comfort picks still to come.",
    "ban2": "Where our draft is weakest so far, and the bans that cover it.",
    "pick2": "The last picks: answers that can't be countered, and the lane to protect.",
    "done": "What this draft gives us and where the risk sits. The game plan below uses this comp.",
}
ROLE_NAME = {"top": "top", "jungle": "jungle", "mid": "mid", "bot": "bot", "support": "support"}
COMFORT_FULL = 20  # games on a champion that count as full comfort (draft score, D-104)
OFF_ROLE_GAMES = 10
LANE_EDGE = 0.53  # side-neutral lane value (p_fair, H1) at or above which a lane is an edge
TOP_BANS = 4

METHOD = {
    "ban": "Their record on the champion against other teams' record on it (edge in points), "
    "from their usual picks for the patch window; locked, banned and picked champions are skipped.",
    "protect": "Our best lane answer to their likely pick in that role: lane win chance from pro "
    "games of the pairing blended with player form; needs 10+ games of basis to count.",
    "their_ban": "Share of their games in which they banned the champion.",
    "answer": "Lane win chance of our best available pick into their pick (or their likely pick), "
    "from pro games of the pairing blended with player form (D-109).",
    "their_comfort": "Their record on their pick against other teams' record on the same champion.",
    "comfort": "Games our player has on the pick; 20+ games counts as full comfort.",
    "offrole": "Pro games of the champion in this role (all patches); under 10 is off-role.",
    "lane_edge": "Lane win chance of the pairing, blended with player form; counted at 10+ games. "
    "Favoured or behind is against the side's even lane (a mirror lane on this side).",
    "lane_risk": "Lane win chance of the pairing, blended with player form; counted at 10+ games. "
    "Favoured or behind is against the side's even lane (a mirror lane on this side).",
    "coverage": "Their picks where our pick in that lane is favoured with 10+ games of basis.",
}


def phase_of(picks: int, bans: int) -> str:
    """Draft phase from how many of the 10 picks and 10 bans are filled (pro order: bans 1-6,
    picks 1-6, bans 7-10, picks 7-10). Coaches often skip bans, so picks lead."""
    if picks >= 10:
        return "done"
    if picks > 6:
        return "pick2"
    if picks == 6:
        return "pick2" if bans >= 10 else "ban2"
    if picks == 0 and bans < 6:
        return "ban1"
    return "pick1"


def _card(
    kind: str,
    tone: str,
    category: str,
    big: str,
    headline: str,
    nums: tuple[float, float, str, int | None],
    k: float,
    evidence: tuple[list[str], list[list[str]]],
    action: str,
    champion: str | None = None,
    them: bool = False,
    scale: float | None = SHARE_SCALE,
) -> dict[str, Any]:
    value, baseline, base_label, n = nums
    cols, rows = evidence
    return {
        "id": f"{kind}:{champion or ''}:{headline[:30]}",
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
        "evidence": {"title": headline, "cols": cols, "rows": rows, "method": METHOD[kind]},
        "action": action,
        "champion": champion,
        "them": them,
    }


def _bans(
    book: dict[str, Any], blocked: set[str], answers: dict[str, dict[str, Any]], k: float, name: str
) -> list[dict[str, Any]]:
    """Ban options: their usual champions that win well above other teams' record on them."""
    out = []
    for r in book["roles"]:
        for c in r["champions"]:
            if c["champion"] in blocked or c["edge"] is None or c["picks"] == 0:
                continue
            wr = c["wins"] / c["picks"]
            if c["edge"] <= 0 or c.get("base_wr") is None:
                continue
            ans = answers.get(r["role"])
            alt = (
                f"Ban it, or answer with {ans['champion']} "
                f"({pct(ans['p_win'])} lane, n {ans['n']})."
                if ans
                else "Ban it, or plan an answer for that role."
            )
            out.append(
                _card(
                    "ban",
                    "them",
                    "Ban option",
                    c["champion"],
                    f"{name} won {c['wins']} of {c['picks']} on {c['champion']}: "
                    f"+{round(c['edge'] * 100)} pts over other teams.",
                    (wr, c["base_wr"], "other teams", c["picks"]),  # M5: other teams' rate
                    k,
                    (
                        ["Champion", "Role", "Their record", "Edge", "n"],
                        [
                            [
                                c["champion"],
                                r["role"],
                                f"{c['wins']}/{c['picks']}",
                                f"+{round(c['edge'] * 100)} pts",
                                str(c["picks"]),
                            ]
                        ],
                    ),
                    alt,
                    c["champion"],
                    True,
                )
            )
    return sorted(out, key=lambda i: -i["score"])[:TOP_BANS]


def _league_ban_share(ctx: Context, champion: str, patch: str | None = None) -> float:
    """Share of all team-games in which a team banned `champion` (the league baseline), over the
    same patch window as their own share (M9; two team-games per game)."""
    bans = ctx.table("team_champion_stats").filter(pl.col("champion") == champion)
    if patch is None:
        team_games = int(ctx.table("teams")["games"].sum()) or 1
    else:
        bans = bans.filter(pl.col("patch") == patch)
        games = ctx.table("patch_games").filter(pl.col("patch") == patch)["games"].sum()
        team_games = 2 * int(games or 0) or 1
    return float(bans["bans_by_team"].sum()) / team_games


def _their_bans(
    ctx: Context, book: dict[str, Any], used: set[str], k: float, name: str
) -> list[dict[str, Any]]:
    """Champions they ban far more often than the league does: expect them gone."""
    games = int(book["form"]["games"]) or 1
    out = []
    for b in book["bans"][:5]:
        if b["champion"] in used:
            continue
        share = b["n"] / games
        league = _league_ban_share(ctx, b["champion"], book["patch"])
        out.append(
            _card(
                "their_ban",
                "them",
                "Their bans",
                b["champion"],
                f"{name} ban {b['champion']} in {pct(share)} of their games "
                f"(league {pct(league)}).",
                (share, league, "league", games),
                k,
                (
                    ["Champion", "Banned", "Their games", "League ban rate"],
                    [[b["champion"], str(b["n"]), str(games), pct(league)]],
                ),
                f"Expect {b['champion']} gone; keep a second option ready.",
                b["champion"],
                True,
            )
        )
    return out


def _roles(score: dict[str, Any], k: float, name: str) -> list[dict[str, Any]]:
    """Answers, lanes, comfort, their comfort and off-role picks from the live draft score. Lanes
    are favoured or behind against the side's even lane (`p_even`), not 50% (H1)."""
    out: list[dict[str, Any]] = []
    even = score["overall"].get("p_even", 0.5)
    for r in score["roles"]:
        role, lane, enemy = r["role"], r["lane"], r["theirs"] or r["expected_enemy"]
        word = ROLE_NAME[role]
        ans = r["answer"]
        if ans and not r["ours"] and enemy:
            kind = "answer" if r["theirs"] else "protect"
            out.append(
                _card(
                    kind,
                    "us" if kind == "answer" else "gold",
                    "Best answer" if kind == "answer" else "Protect",
                    ans["champion"],
                    f"Into {enemy}{'' if r['theirs'] else ' (their likely pick)'}: "
                    f"{pct(ans['p_win'])} lane on {ans['n']} games.",
                    (ans["p_win"], even, "even lane", ans["n"]),
                    k,
                    (
                        ["Our pick", "Into", "Lane win", "n", "In our pool"],
                        [
                            [
                                ans["champion"],
                                enemy,
                                pct(ans["p_win"]),
                                str(ans["n"]),
                                "yes" if ans["in_pool"] else "no",
                            ]
                        ],
                    ),
                    f"Take it for {word}" + (" now." if r["theirs"] else " if it survives bans."),
                    ans["champion"],
                )
            )
        if lane and lane["counted"] and r["ours"] and r["theirs"]:
            p, n, p_fair = lane["p_win"], lane["basis_games"], lane["p_fair"]
            rows = [[word, r["ours"], r["theirs"], pct(p), str(n), lane["source"]]]
            cols = ["Role", "Ours", "Theirs", "Lane win", "Basis", "Source"]
            if p_fair < 0.5:
                out.append(
                    _card(
                        "lane_risk",
                        "them",
                        "Lane to hold",
                        pct(p),
                        f"{r['ours']} into {r['theirs']}: our {word} lane is behind.",
                        (p, even, "even lane", n),
                        k,
                        (cols, rows),
                        f"Give {word} early cover, or play for later spikes there.",
                        r["ours"],
                    )
                )
            elif p_fair >= LANE_EDGE:
                out.append(
                    _card(
                        "lane_edge",
                        "us",
                        "Lane edge",
                        pct(p),
                        f"{r['ours']} into {r['theirs']}: our {word} lane is favoured.",
                        (p, even, "even lane", n),
                        k,
                        (cols, rows),
                        f"Play through {word} early.",
                        r["ours"],
                    )
                )
        tc = r.get("their_comfort")
        if tc and r["theirs"] and tc["picks"]:
            wr = tc["wins"] / tc["picks"]
            out.append(
                _card(
                    "their_comfort",
                    "them",
                    "Their comfort",
                    r["theirs"],
                    f"{name} won {tc['wins']} of {tc['picks']} on {r['theirs']}.",
                    (wr, tc["base_wr"], "other teams", tc["picks"]),  # M5: other teams' rate
                    k,
                    (
                        ["Champion", "Their record", "Edge"],
                        [
                            [
                                r["theirs"],
                                f"{tc['wins']}/{tc['picks']}",
                                f"+{round(tc['edge'] * 100)} pts",
                            ]
                        ],
                    ),
                    f"Respect their {word} {r['theirs']}; it is a practised pick.",
                    r["theirs"],
                    True,
                )
            )
        c = r["comfort"]
        if c and r["ours"] and c["games"] < COMFORT_FULL // 2:
            out.append(
                _card(
                    "comfort",
                    "gold",
                    "Comfort gap",
                    f"{c['games']} game{'' if c['games'] == 1 else 's'}",
                    f"{c['player'] or 'Our player'} has {c['games']} pro "
                    f"game{'' if c['games'] == 1 else 's'} on {r['ours']}.",
                    (float(c["games"]), float(COMFORT_FULL), "full comfort", c["games"]),
                    k,
                    (
                        ["Player", "Champion", "Games", "Won"],
                        [[c["player"] or "?", r["ours"], str(c["games"]), str(c["wins"])]],
                    ),
                    "Consider a pick with more games, or accept the risk.",
                    r["ours"],
                    scale=float(COMFORT_FULL),
                )
            )
        for who, champ, games in (
            ("ours", r["ours"], r["ours_role_games"]),
            ("theirs", r["theirs"], r["theirs_role_games"]),
        ):
            if champ and games is not None and games < OFF_ROLE_GAMES:
                out.append(
                    _card(
                        "offrole",
                        "gold",
                        "Off-role",
                        champ,
                        f"{'Our' if who == 'ours' else 'Their'} {champ} is off-role in {word}: "
                        f"{games} pro games there.",
                        (float(games), float(OFF_ROLE_GAMES), "10 games", games),
                        k,
                        (["Champion", "Role", "Pro games in role"], [[champ, word, str(games)]]),
                        "Low data: read its lane numbers with care.",
                        champ,
                        who == "theirs",
                        scale=float(OFF_ROLE_GAMES),
                    )
                )
    cov = score["coverage"]
    if cov["n"] and cov["score"] is not None:
        out.append(
            _card(
                "coverage",
                "us",
                "Coverage",
                f"{cov['covered'] or 0} of {cov['n']}",
                f"Our picks answer {cov['covered'] or 0} of their {cov['n']} picks "
                "with 10+ games of basis.",
                (cov["score"], 0.5, "half", cov["n"]),
                k,
                (["Answered", "Their picks"], [[str(cov["covered"] or 0), str(cov["n"])]]),
                "Answer the open lanes last, when their pick is known.",
                scale=0.5,  # full coverage = effect 1, so a 3-pick sample cannot lead
            )
        )
    return out


def _headline(phase: str, story: list[dict[str, Any]], score: dict[str, Any]) -> str:
    o = score["overall"]
    if phase == "done":
        lanes = [r for r in score["roles"] if r["lane"] and r["lane"]["counted"]]
        fav = sum(1 for r in lanes if r["lane"]["p_fair"] >= 0.5)
        risk = [r["role"] for r in lanes if r["lane"]["p_fair"] < 0.5]
        tail = f"hold {', '.join(risk)}" if risk else "no losing lane"
        return f"{pct(o['win_chance'], 1)} draft: {fav} of {len(lanes)} lanes favoured, {tail}"
    if not story:
        return f"{PHASE_LABEL[phase]}: nothing stands out yet"
    top = story[0]
    enemy = top["headline"].split(":")[0].replace("Into ", "their ")
    templates = {
        "ban": f"Ban option: {top['champion']}, their best open champion",
        "their_ban": f"Expect {top['champion']} banned",
        "protect": f"Keep {top['champion']} for {enemy}",
        "answer": f"{top['champion']} answers {top['headline'].split(':')[0].replace('Into ', '')}",
        "lane_risk": f"Close the gap: {top['headline'].split(':')[0]}",
        "lane_edge": f"Lean on {top['champion']}",
        "their_comfort": f"Respect their {top['champion']}",
        "comfort": f"Comfort gap on {top['champion']}",
        "offrole": f"{top['champion']} is off-role: low data",
        "coverage": f"Coverage {top['big']}",
    }
    return templates.get(top["kind"], top["headline"])


def draft_story(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    current: tuple[list[dict[str, str]], list[dict[str, str]], list[str]],
    series_picks: list[list[str]],
    patch: str | None,
) -> dict[str, Any]:
    """Ranked draft findings for the phase the draft is in (ours, theirs, bans = `current`)."""
    ours, theirs, bans = current
    for b in bans:
        ctx.check_champion(b)
    k = float(ctx.settings.usage.prior_games)
    score = draft_score(ctx, our_team, their_team, side, ours, theirs, series_picks, patch)
    book = playbook(ctx, their_team, patch)
    name = book["team"]
    phase = phase_of(len(ours) + len(theirs), len(bans))
    used = {p["champion"] for p in [*ours, *theirs]} | set(bans)
    blocked = used | {c for game in series_picks for c in game}
    answers = {r["role"]: r["answer"] for r in score["roles"] if r["answer"]}
    items = _roles(score, k, name)
    if phase in ("ban1", "ban2"):
        items += _bans(book, blocked, answers, k, name)
    if phase == "ban1":
        items += _their_bans(ctx, book, used, k, name)
    wanted = PHASE_KINDS[phase]
    story, quiet = rank([i for i in items if i["kind"] in wanted])
    o = score["overall"]
    return {
        "phase": phase,
        "phase_label": PHASE_LABEL[phase],
        "headline": _headline(phase, story, score),
        "lead": LEAD[phase],
        "win_chance": o["win_chance"],
        "start_wp": o["start_wp"],
        "story": story,
        "quiet": quiet + [i for i in items if i["kind"] not in wanted],
    }
