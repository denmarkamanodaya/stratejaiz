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
    }


def locked_set(series_picks: list[list[str]]) -> list[str]:
    """Champions picked in earlier games of the series, by either team (hard Fearless)."""
    return sorted({c for game in series_picks for c in game})


def draft_board(
    ctx: Context, our_team: str, their_team: str, series_picks: list[list[str]], game_number: int
) -> dict[str, Any]:
    """Lock set, their remaining comfort picks per player, ban and pick suggestions."""
    ctx.check_team(our_team)
    ctx.check_team(their_team)
    locked = set(locked_set(series_picks))
    pools = ctx.table("player_pools")
    theirs = roster(ctx, their_team)
    ours = roster(ctx, our_team)
    their_pools, ban_scores = {}, {}
    for role, player in theirs.items():
        pool = pools.filter(
            pl.col("player_id") == player["player_id"], ~pl.col("champion").is_in(locked)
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
            ban_scores[r["champion"]] = ban_scores.get(r["champion"], 0.0) + float(r["share"]) * (
                0.5 + r["wr"]
            )
    priors = (
        ctx.table("draft_priors")
        .filter(
            pl.col("team_id") == their_team,
            pl.col("game_number") == game_number,
            pl.col("action") == "pick",
            ~pl.col("champion").is_in(locked),
        )
        .group_by("champion")
        .agg(pl.col("p").sum())
    )
    for r in priors.to_dicts():
        ban_scores[r["champion"]] = ban_scores.get(r["champion"], 0.0) + float(r["p"])
    bans = sorted(ban_scores.items(), key=lambda kv: kv[1], reverse=True)[:TOP]
    our_pools = {}
    for role, player in ours.items():
        pool = pools.filter(
            pl.col("player_id") == player["player_id"], ~pl.col("champion").is_in(locked)
        )
        our_pools[role] = [
            {"champion": r["champion"], "n": int(r["n"]), "wr": round(r["wr"], 3)}
            for r in pool.sort("n_eff", descending=True).head(TOP).to_dicts()
        ]
    return {
        "game_number": game_number,
        "locked": sorted(locked),
        "their_pools": their_pools,
        "ban_suggestions": [{"champion": c, "score": round(s, 3)} for c, s in bans],
        "our_pools": our_pools,
        "note": "Suggestions rank options from pro history; locked champions never appear.",
    }
