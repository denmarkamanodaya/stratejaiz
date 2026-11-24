"""Draft analysis (D-104): the opponent's playbook for a patch window, and a live score of our
draft (win-chance estimate, lane matchups, our players' comfort, counters to their picks). Pure.

Numbers come from the gold tables and models; the web client turns `plays` into fixed sentences
(hard rule 3). Every figure carries its n; fewer than 10 games is `low_data` (hard rule 4).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, AdviceError, Context, cache_key, memo
from stratejaiz.advise.draft_chance import draft_chance
from stratejaiz.advise.lane_estimate import estimate
from stratejaiz.advise.lanes import counter_picks
from stratejaiz.advise.orgs import org_report
from stratejaiz.advise.scout import roster
from stratejaiz.advise.snowball import parts as snowball_parts
from stratejaiz.advise.team_champions import team_records
from stratejaiz.advise.team_start import team_start
from stratejaiz.advise.usage import top_by_role
from stratejaiz.settings import Settings

LOW_DATA_N = 10
TOP_PER_ROLE = 3
COMFORT_FULL_GAMES = 20  # 20+ games on a champion counts as full comfort
THEIR_COMFORT_EDGE = (
    0.10  # their team record on a champion this far above its average = comfort pick
)
OBJECTIVES = ("void_grub", "dragon", "herald", "baron")


def _window(frame: pl.DataFrame, patch: str | None) -> pl.DataFrame:
    return frame if patch is None else frame.filter(pl.col("patch") == patch)


def _one(ctx: Context, table: str, team_id: str) -> dict[str, Any] | None:
    rows = ctx.table(table).filter(pl.col("team_id") == team_id).to_dicts()
    return rows[0] if rows else None


def _num(value: Any, digits: int = 4) -> float | None:
    return None if value is None else round(float(value), digits)


def _build_path(ctx: Context, champion: str, role: str) -> dict[str, Any] | None:
    rows = ctx.table("build_paths").filter(
        pl.col("champion") == champion, pl.col("role") == role, pl.col("rank") == 1
    )
    if rows.is_empty():
        return None
    r = rows.row(0, named=True)
    return {"items": r["path"].split(" > "), "n": int(r["n"]), "low_data": bool(r["low_data"])}


def _usual_picks(ctx: Context, team_id: str, patch: str | None) -> list[dict[str, Any]]:
    """Per role: the window's main player and the team's top champions there by usage score, with
    items."""
    return memo(ctx, cache_key("usual_picks", team_id, patch), lambda: _usual(ctx, team_id, patch))


def _usual(ctx: Context, team_id: str, patch: str | None) -> list[dict[str, Any]]:
    ranked = top_by_role(ctx, team_id, patch, TOP_PER_ROLE)  # by usage score (D-108)
    records = {
        r["champion"]: r
        for r in team_records(ctx, patch).filter(pl.col("team_id") == team_id).to_dicts()
    }
    players = _window(ctx.table("org_rosters").filter(pl.col("team_id") == team_id), patch)
    out = []
    for role in ROLES:
        main = (
            players.filter(pl.col("role") == role)
            .group_by("player_name")
            .agg(pl.col("games").sum())
            .sort("games", descending=True)
            .head(1)
            .to_dicts()
        )
        champs = []
        for r in ranked[role]:
            rec = records.get(r["champion"])
            champs.append(
                {
                    "champion": r["champion"],
                    "picks": int(r["games"]),
                    "wins": int(r["wins"]),
                    "usage_score": r["score"],
                    "shrunk_wr": _num(rec["shrunk_wr"]) if rec else None,
                    "base_wr": _num(rec["base_wr"]) if rec else None,
                    "edge": _num(rec["edge"]) if rec else None,
                    "low_data": int(r["games"]) < LOW_DATA_N,
                    "build": _build_path(ctx, r["champion"], role),
                }
            )
        out.append(
            {
                "role": role,
                "player": main[0]["player_name"] if main else None,
                "player_games": int(main[0]["games"]) if main else 0,
                "champions": champs,
            }
        )
    return out


def _styles(ctx: Context, team_id: str) -> dict[str, Any]:
    """Fast-start and slow-start game summaries (D-139, `team_styles`, all patches)."""
    rows = ctx.table("team_styles").filter(pl.col("team_id") == team_id).sort("style").to_dicts()
    styles = [
        {
            "style": r["style"],
            "games": int(r["games"]),
            "win_rate": _num(r["wins"] / r["games"]) if r["games"] else None,
            "gd15": _num(r["gd15"], 0),
            "first_dragon": _num(r["first_dragon"]),
            "first_herald": _num(r["first_herald"]),
            "first_grub": _num(r["first_grub"]),
            "first_tower": _num(r["first_tower"]),
            "avg_duration_s": _num(r["avg_duration_s"], 0),
            "kills10": _num(r["kills10"], 2),
            "n": int(r["games"]),
            "low_data": bool(r["low_data"]),
        }
        for r in rows
    ]
    cut = float(rows[0]["kills10_cut"]) if rows else None
    return {"styles": styles, "kills10_cut": cut}


def _plays(ctx: Context, team_id: str) -> list[dict[str, Any]]:
    """Structured facts for the "Possible game plays" list (all patches; low data flagged)."""
    plays: list[dict[str, Any]] = []
    jungle = _one(ctx, "jungle_paths_team", team_id)
    if jungle:
        top_side = jungle["own_jungle_top"] or 0.0
        bot_side = jungle["own_jungle_bot"] or 0.0
        plays.append(
            {
                "kind": "jungle_start",
                "side": "top" if top_side >= bot_side else "bot",
                "share": _num(max(top_side, bot_side)),
                "path": jungle["top_path"],
                "n": int(jungle["n"]),
                "low_data": bool(jungle["low_data"]),
            }
        )
        lanes = {lane: jungle[f"first_gank_{lane}"] or 0.0 for lane in ("top", "mid", "bot")}
        lane = max(lanes, key=lanes.get)
        plays.append(
            {
                "kind": "first_gank",
                "lane": lane,
                "share": _num(lanes[lane]),
                "t": _num(jungle["first_gank_p50"], 0),
                "n": int(jungle["n"]),
                "low_data": bool(jungle["low_data"]),
            }
        )
    for objective in OBJECTIVES:
        w = ctx.table("objective_windows").filter(
            pl.col("team_id") == team_id, pl.col("objective") == objective
        )
        if w.height:
            r = w.row(0, named=True)
            plays.append(
                {
                    "kind": "objective",
                    "objective": objective,
                    "t": _num(r["p50"], 0),
                    "share": _num(r["first_rate"]),
                    "n": int(r["n"]),
                    "low_data": bool(r["low_data"]),
                }
            )
    tend = _one(ctx, "team_tendencies", team_id)
    if tend:
        n = int(tend["n"])
        # n = games led (or trailed) at 15:00, the rate's own denominator; no rate, no play (H3).
        for kind, part in zip(("snowball", "comeback"), snowball_parts(tend).values(), strict=True):
            if part:
                plays.append(
                    {
                        "kind": kind,
                        "share": _num(part["rate"]),
                        "n": part["n"],
                        "low_data": part["low_data"],
                    }
                )
        plays.append(
            {
                "kind": "early_kills",
                "value": _num(tend["early_kills_per_game"], 2),
                "n": n,
                "low_data": bool(tend["low_data"]),
            }
        )
    return plays


def playbook(ctx: Context, team_id: str, patch: str | None = None) -> dict[str, Any]:
    """The opponent's playbook for the patch window: form, usual picks with items, game plays."""
    org = org_report(ctx, team_id, patch)  # validates the team and the patch
    return {
        "team_id": team_id,
        "team": org["team"],
        "patch": patch,
        "patches": org["patches"],
        "form": org["record"],
        "roles": _usual_picks(ctx, team_id, patch),
        "plays": _plays(ctx, team_id),
        **_styles(ctx, team_id),
        "signature_picks": org["signature_picks"][:5],
        "bans": org["bans"],
    }


def _role_games(ctx: Context, champion: str | None, role: str) -> int | None:
    """Pro games of `champion` in `role` (all patches); None when no champion is given."""
    if champion is None:
        return None
    base = ctx.table("champ_role_baseline").filter(
        pl.col("champion") == champion, pl.col("role") == role
    )
    return int(base["n"].sum()) if base.height else 0


def _comfort(ctx: Context, player: dict[str, Any] | None, champion: str) -> dict[str, Any]:
    """Our player's record on the champion, with a High / Medium / Low band."""
    games, wins = 0, 0
    if player:
        rows = ctx.table("player_pools").filter(
            pl.col("player_id") == player["player_id"], pl.col("champion") == champion
        )
        if rows.height:
            games, wins = int(rows["n"][0]), int(rows["wins"][0])
    wr = wins / games if games else None
    level = (
        "high" if games >= LOW_DATA_N and (wr or 0) >= 0.5 else "medium" if games >= 3 else "low"
    )
    return {
        "player": player["player_name"] if player else None,
        "games": games,
        "wins": wins,
        "win_rate": _num(wr),
        "level": level,
        "low_data": games < LOW_DATA_N,
    }


def _answer(
    ctx: Context, role: str, enemy: str, blocked: set[str], player: dict[str, Any] | None, side: str
) -> dict[str, Any] | None:
    """Our best unlocked answer to `enemy` in `role` with 10+ games of the pairing: from the
    player's pool first, else anyone; None when no pairing has that much data."""
    pool = None
    if player:
        pool = (
            ctx.table("player_pools")
            .filter(pl.col("player_id") == player["player_id"])["champion"]
            .to_list()
        )

    # Only answers backed by 10+ pro games of that exact pairing (owner: everything needs a basis).
    def supported(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in candidates if not r["low_data"]]

    rows = supported(counter_picks(ctx, role, enemy, sorted(blocked), pool or None, side, top=10))
    in_pool = bool(rows)
    if not rows:
        rows = supported(counter_picks(ctx, role, enemy, sorted(blocked), None, side, top=10))
    if not rows:
        return None
    r = rows[0]
    return {
        "champion": r["champion"],
        "p_win": r["p_win"],
        "n": r["n"],
        "low_data": r["low_data"],
        "in_pool": in_pool,
    }


def draft_score(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    series_picks: list[list[str]],
    patch: str | None = None,
    settings: Settings | None = None,
    answers: bool = True,
) -> dict[str, Any]:
    """Live score of the current (possibly partial) draft. `settings` previews unsaved values;
    `answers=False` skips the per-role best answers (the win chance does not use them)."""
    if settings is None:
        key = cache_key(
            "draft_score", our_team, their_team, side, ours, theirs, series_picks, patch, answers
        )
        return memo(
            ctx,
            key,
            lambda: _draft_score(
                ctx, our_team, their_team, side, ours, theirs, series_picks, patch, None, answers
            ),
        )
    return _draft_score(
        ctx, our_team, their_team, side, ours, theirs, series_picks, patch, settings, answers
    )


def _draft_score(
    ctx: Context,
    our_team: str,
    their_team: str,
    side: str,
    ours: list[dict[str, str]],
    theirs: list[dict[str, str]],
    series_picks: list[list[str]],
    patch: str | None,
    settings: Settings | None,
    answers: bool,
) -> dict[str, Any]:
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    for p in [*ours, *theirs]:
        ctx.check_champion(p["champion"])
    if patch is not None and patch not in org_report(ctx, their_team)["patches"]:
        raise AdviceError(
            "UNKNOWN_PATCH", f"{ctx.team_names[their_team]} played no games on patch {patch}"
        )
    our_by_role = {p["role"]: p["champion"] for p in ours}
    their_by_role = {p["role"]: p["champion"] for p in theirs}
    locked = {c for game in series_picks for c in game}
    blocked = locked | set(our_by_role.values()) | set(their_by_role.values())
    our_roster = roster(ctx, our_team)
    their_roster = roster(ctx, their_team)
    cfg = settings or ctx.settings
    records = {
        r["champion"]: r
        for r in team_records(ctx).filter(pl.col("team_id") == their_team).to_dicts()
    }
    likely = {
        r["role"]: r["champions"][0]["champion"]
        for r in _usual_picks(ctx, their_team, patch)
        if r["champions"]
    }

    ts = team_start(ctx, our_team, their_team, side)  # side + both teams' side records (D-144)
    start = ts["start"]
    rows, lane_wins = [], []
    shown = 0
    covered = 0
    enemy_count = 0
    for role in ROLES:
        ours_c, theirs_c = our_by_role.get(role), their_by_role.get(role)
        lane = (
            estimate(
                ctx,
                role,
                ours_c,
                theirs_c,
                side,
                (our_roster.get(role), their_roster.get(role)),
                (our_team, their_team),
                (cfg.usage, cfg.lane),
            )
            if ours_c and theirs_c
            else None
        )
        counted = bool(lane) and lane["counted"]  # matchup + form games used reach 10 (D-109)
        if lane:
            shown += 1
        if counted:
            lane_wins.append(lane["p_win"])
        enemy = theirs_c or (likely.get(role) if likely.get(role) not in blocked else None)
        answer = (
            _answer(ctx, role, enemy, blocked, our_roster.get(role), side)
            if enemy and answers
            else None
        )
        if theirs_c:
            enemy_count += 1
            # Covered only when OUR pick is favoured with a basis, not when an answer merely exists.
            # The threshold reads the side-neutral lane value, so the side isn't counted (H1).
            if counted and lane["p_fair"] >= cfg.lane.cover_threshold:
                covered += 1
        rec = records.get(theirs_c) if theirs_c else None
        their_comfort = (
            {
                "picks": int(rec["picks"]),
                "wins": int(rec["wins"]),
                "edge": round(float(rec["edge"]), 4),
                "base_wr": round(float(rec["base_wr"]), 4),
            }
            if rec and rec["picks"] >= LOW_DATA_N and rec["edge"] >= THEIR_COMFORT_EDGE
            else None
        )
        rows.append(
            {
                "role": role,
                "ours": ours_c,
                "theirs": theirs_c,
                "expected_enemy": None if theirs_c else enemy,
                "lane": {
                    "p_win": lane["p_win"],
                    "p_fair": lane["p_fair"],
                    "n": lane["n"],
                    "low_data": lane["low_data"],
                    "counted": counted,
                    "source": lane["source"],
                    "basis_games": lane["basis_games"],
                    "p_matchup": lane["p_matchup"],
                    "prior": lane["prior"],
                    "prior_weight": lane["prior_weight"],
                    "form_ours": lane["form_ours"],
                    "form_theirs": lane["form_theirs"],
                }
                if lane
                else None,
                "their_comfort": their_comfort,
                "ours_role_games": _role_games(ctx, ours_c, role),
                "theirs_role_games": _role_games(ctx, theirs_c, role),
                "comfort": _comfort(ctx, our_roster.get(role), ours_c) if ours_c else None,
                "answer": answer,
            }
        )
    chance = draft_chance(ctx, side, start, lane_wins)  # side counted once (H1, M8)
    comforts = [r["comfort"] for r in rows if r["comfort"]]
    comfort_score = (
        sum(min(c["games"], COMFORT_FULL_GAMES) / COMFORT_FULL_GAMES for c in comforts)
        / len(comforts)
        if comforts
        else None
    )
    return {
        "overall": {
            "win_chance": chance["win"],
            "start_wp": round(start, 4),
            "side_wp": ts["side_wp"],
            "team_edge": ts["team_edge"],
            "teams": [ts["ours"], ts["theirs"]],
            "start_steps": ts["steps"],
            "their_view": ts["their_view"],
            "start_terms": ts["terms"],
            "start_swapped": ts["swapped"],
            "start_coverage": ts["coverage"],
            "lane_edge": chance["lane_edge"],
            "p_even": chance["p_even"],
            "n_lanes": len(lane_wins),
            "n_lanes_shown": shown,
            "basis": "Start = M1 at 0:00 on this side plus both teams' records on these sides"
            " (pulled toward the league); then each lane with 10+ games of basis adds a fifth of"
            " its log-odds edge over the side's neutral lane",
        },
        "lanes": {
            "mean_p_win": round(sum(lane_wins) / len(lane_wins), 4) if lane_wins else None,
            "n": len(lane_wins),
        },
        "comfort": {"score": _num(comfort_score), "n": len(comforts)},
        "coverage": {
            "score": round(covered / enemy_count, 4) if enemy_count else None,
            "covered": covered,
            "n": enemy_count,
        },
        "roles": rows,
    }
