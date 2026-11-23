"""Opponent intelligence: scout report and the Fearless draft board (P7). Pure.

Hard Fearless (D-16): every champion picked by either team earlier in the series is locked and
never appears in suggestions.
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, Context

TOP = 5
LOW_DATA_N = 10


def _rows(frame: pl.DataFrame) -> list[dict[str, Any]]:
    return frame.to_dicts()


def roster(ctx: Context, team_id: str) -> dict[str, dict[str, Any]]:
    """Default lineup by role (most frequent player per role over the last 10 games)."""
    rows = ctx.table("rosters").filter(pl.col("team_id") == team_id)
    return {r["role"]: r for r in rows.to_dicts()}


def scout_report(ctx: Context, team_id: str) -> dict[str, Any]:
    """Identity, tendencies, draft priorities, players, jungle habits, objectives, head-to-head."""
    ctx.check_team(team_id)

    def t(name: str) -> pl.DataFrame:
        return ctx.table(name).filter(pl.col("team_id") == team_id)

    lineup = roster(ctx, team_id)
    ids = [r["player_id"] for r in lineup.values()]
    dossiers = ctx.table("player_dossiers").filter(pl.col("player_id").is_in(ids))
    priority = (
        t("draft_priority").filter(pl.col("game_number") == "*").sort("rate", descending=True)
    )
    h2h = (
        t("head_to_head")
        .sort("n", descending=True)
        .head(TOP)
        .with_columns(opponent=pl.col("opp_id").replace_strict(ctx.team_names, default=None))
    )
    return {
        "team_id": team_id,
        "name": ctx.team_names[team_id],
        "identity": _rows(t("team_identity")),
        "tendencies": _rows(t("team_tendencies")),
        "draft_priority": {
            ph: _rows(priority.filter(pl.col("phase") == ph).head(TOP))
            for ph in ("B1-B3", "P1-P3", "B4-B5", "P4-P5")
        },
        "roster": [{"role": role, **lineup[role]} for role in ROLES if role in lineup],
        "players": _rows(dossiers),
        "jungle": _rows(t("jungle_paths_team")),
        "objectives": _rows(t("objective_windows")),
        "head_to_head": _rows(h2h),
        # Locks are applied by the client (the scout request carries no series state).
        "signature_picks": _signatures(ctx, team_id),
    }


def _signatures(ctx: Context, team_id: str) -> list[dict[str, Any]]:
    from stratejaiz.advise.team_champions import signature_picks

    return signature_picks(ctx, team_id, set(), drop_locked=False)


def locked_set(series_picks: list[list[str]]) -> list[str]:
    """Champions picked in earlier games of the series, by either team (hard Fearless)."""
    return sorted({c for game in series_picks for c in game})


def draft_board(
    ctx: Context,
    our_team: str,
    their_team: str,
    series_picks: list[list[str]],
    game_number: int,
    current: dict[str, Any] | None = None,
    pick_role: str | None = None,
    side: str = "blue",
) -> dict[str, Any]:
    """Lock set, their remaining comfort picks per player, ban and pick suggestions.

    `current` is the game being drafted now: `ours` / `theirs` (role + champion) and `bans`.
    Champions locked by earlier games or already picked/banned in this game never appear.
    """
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    current = current or {}
    locked = set(locked_set(series_picks))
    used = {p["champion"] for k in ("ours", "theirs") for p in current.get(k, [])}
    used |= set(current.get("bans", []))
    blocked = locked | used
    pools = ctx.table("player_pools")
    their_pools, comfort = _their_comfort(pools, roster(ctx, their_team), blocked)
    bans = _ban_suggestions(ctx, their_team, game_number, blocked, comfort)
    ours = roster(ctx, our_team)
    our_pools = {}
    for role, player in ours.items():
        pool = pools.filter(
            pl.col("player_id") == player["player_id"], ~pl.col("champion").is_in(locked)
        )
        our_pools[role] = [
            {"champion": r["champion"], "n": int(r["n"]), "wr": round(r["wr"], 3)}
            for r in pool.sort("n_eff", descending=True).head(TOP).to_dicts()
        ]
    picks = []
    if pick_role:
        enemy = next(
            (p["champion"] for p in current.get("theirs", []) if p["role"] == pick_role), None
        )
        picks = pick_suggestions(ctx, pick_role, ours.get(pick_role), enemy, blocked, side)
    return {
        "game_number": game_number,
        "locked": sorted(locked),
        "unavailable": sorted(used),
        "their_pools": their_pools,
        "ban_suggestions": bans,
        "pick_role": pick_role,
        "pick_suggestions": picks,
        "our_pools": our_pools,
        "note": "Suggestions rank options from pro history; locked champions never appear.",
    }


def _their_comfort(
    pools: pl.DataFrame, theirs: dict[str, dict[str, Any]], blocked: set[str]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Their players' top unlocked picks, plus the best comfort entry per champion."""
    their_pools: dict[str, Any] = {}
    comfort: dict[str, dict[str, Any]] = {}
    for role, player in theirs.items():
        pool = pools.filter(
            pl.col("player_id") == player["player_id"], ~pl.col("champion").is_in(blocked)
        )
        top = pool.sort("n_eff", descending=True).head(TOP).to_dicts()
        their_pools[role] = {
            "player": player["player_name"],
            "comfort": [
                {
                    "champion": r["champion"],
                    "n": int(r["n"]),
                    "wr": round(r["wr"], 3),
                    "low_data": int(r["n"]) < LOW_DATA_N,
                }
                for r in top
            ],
        }
        for r in top:
            entry = comfort.setdefault(
                r["champion"],
                {"score": 0.0, "role": role, "player": player["player_name"], "n": 0, "wr": 0.0},
            )
            entry["score"] += float(r["share"]) * (0.5 + r["wr"])
            if int(r["n"]) > entry["n"]:
                entry.update(role=role, player=player["player_name"], n=int(r["n"]), wr=r["wr"])
    return their_pools, comfort


TEAM_EDGE_WEIGHT = 4.0  # a +15-point edge over 20+ games adds 0.6, about one strong comfort pick


def _ban_suggestions(
    ctx: Context,
    their_team: str,
    game_number: int,
    blocked: set[str],
    comfort: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Ban options: their players' comfort, their draft priors for this game number, and their
    team record on the champion (edge over the champion's average, D-101)."""
    from stratejaiz.advise.team_champions import signature_picks, team_records

    priors = dict(
        ctx.table("draft_priors")
        .filter(
            pl.col("team_id") == their_team,
            pl.col("game_number") == game_number,
            pl.col("action") == "pick",
            ~pl.col("champion").is_in(blocked),
        )
        .group_by("champion")
        .agg(pl.col("p").sum())
        .rows()
    )
    records = {
        r["champion"]: r
        for r in team_records(ctx).filter(pl.col("team_id") == their_team).to_dicts()
    }
    signatures = {
        r["champion"] for r in signature_picks(ctx, their_team, blocked, drop_locked=True)
    }

    def team_bonus(champ: str) -> float:
        r = records.get(champ)
        if not r:
            return 0.0
        return TEAM_EDGE_WEIGHT * max(float(r["edge"]), 0.0) * min(int(r["picks"]), 20) / 20

    names = (set(comfort) | set(priors) | signatures) - blocked
    scored = sorted(
        (
            (c, comfort.get(c, {}).get("score", 0.0) + float(priors.get(c, 0.0)) + team_bonus(c))
            for c in names
        ),
        key=lambda kv: kv[1],
        reverse=True,
    )[:TOP]
    out = []
    for champ, score in scored:
        info = comfort.get(champ, {})
        rec = records.get(champ)
        out.append(
            {
                "champion": champ,
                "score": round(score, 3),
                "role": info.get("role"),
                "player": info.get("player"),
                "n": int(info.get("n", 0)),
                "wr": round(float(info.get("wr", 0.0)), 3) if info else None,
                "prior": round(float(priors.get(champ, 0.0)), 3),
                "low_data": int(info.get("n", 0)) < LOW_DATA_N,
                "team_picks": int(rec["picks"]) if rec else 0,
                "team_wins": int(rec["wins"]) if rec else 0,
                "team_wr": round(float(rec["shrunk_wr"]), 4) if rec else None,
                "team_edge": round(float(rec["edge"]), 4) if rec else None,
                "base_wr": round(float(rec["base_wr"]), 4) if rec else None,
                "team_low_data": (int(rec["picks"]) < LOW_DATA_N) if rec else True,
            }
        )
    return out


def pick_suggestions(
    ctx: Context,
    role: str,
    player: dict[str, Any] | None,
    enemy: str | None,
    blocked: set[str],
    side: str,
) -> list[dict[str, Any]]:
    """Pick options for one role: our player's unlocked pool plus counters to their laner.

    With the enemy laner known, every option carries the lane win chance (M2) and its n, and
    options sort by it (supported pairs first). Without it, options follow our player's pool.
    """
    from stratejaiz.advise.lanes import counter_picks, lane_report

    pool: dict[str, dict[str, Any]] = {}
    if player:
        rows = (
            ctx.table("player_pools")
            .filter(pl.col("player_id") == player["player_id"], ~pl.col("champion").is_in(blocked))
            .sort("n_eff", descending=True)
            .head(8)
            .to_dicts()
        )
        pool = {r["champion"]: r for r in rows}
    names = list(pool)
    if enemy:
        names += [
            r["champion"]
            for r in counter_picks(ctx, role, enemy, sorted(blocked), None, side, top=5)
            if r["champion"] not in pool
        ]
    out = []
    for champ in names:
        mine = pool.get(champ)
        lane = lane_report(ctx, role, champ, enemy, side) if enemy else None
        out.append(
            {
                "champion": champ,
                "role": role,
                "player_n": int(mine["n"]) if mine else 0,
                "player_wr": round(mine["wr"], 3) if mine else None,
                "vs": enemy,
                "p_win": lane["p_win"] if lane else None,
                "n": lane["n"] if lane else (int(mine["n"]) if mine else 0),
                "low_data": (lane["low_data"] if lane else int(mine["n"]) < LOW_DATA_N)
                if (lane or mine)
                else True,
                "source": "our player's pool" if mine else "counter to their laner",
            }
        )
    if enemy:
        out.sort(key=lambda r: (r["low_data"], -(r["p_win"] or 0.0)))
    return out[:6]
