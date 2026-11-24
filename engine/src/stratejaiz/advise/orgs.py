"""Org (team) dossier for the Orgs screen: record, roster, form, picks, bans and every head-to-head
matchup, for all patches or one patch (D-103). Pure.

Built from the aggregate gold tables `org_matchups`, `org_rosters`, `h2h_champions` and
`team_champion_stats`, so it works the same in the hosted demo (gold only, hard rule 2).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.advise.snowball import parts as snowball_parts
from stratejaiz.advise.team_champions import signature_picks
from stratejaiz.stats.core import patch_ordinal

LOW_DATA_N = 10
TOP_CHAMPIONS = 6
SUMS = (
    "games",
    "wins",
    "duration_s_sum",
    "gd15_sum",
    "gd15_n",
    "first_dragon",
    "first_baron",
    "kills_sum",
    "deaths_sum",
)


def _window(frame: pl.DataFrame, patch: str | None) -> pl.DataFrame:
    return frame if patch is None else frame.filter(pl.col("patch") == patch)


def _rate(num: float, den: float) -> float | None:
    return round(num / den, 4) if den else None


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    """Rates from one summed row of `org_matchups`; every rate keeps its n."""
    games, wins = int(row["games"]), int(row["wins"])
    return {
        "games": games,
        "wins": wins,
        "losses": games - wins,
        "win_rate": _rate(wins, games),
        "avg_duration_s": _rate(row["duration_s_sum"], games),
        "avg_gd15": _rate(row["gd15_sum"], row["gd15_n"]),
        "gd15_n": int(row["gd15_n"]),
        "first_dragon_rate": _rate(row["first_dragon"], games),
        "first_baron_rate": _rate(row["first_baron"], games),
        "kills_per_game": _rate(row["kills_sum"], games),
        "deaths_per_game": _rate(row["deaths_sum"], games),
        "low_data": games < LOW_DATA_N,
    }


def _sum(frame: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    return (
        frame.group_by(by).agg(pl.col(c).sum() for c in SUMS)
        if by
        else frame.select(pl.col(c).sum() for c in SUMS)
    )


def _check(ctx: Context, team_id: str, patch: str | None) -> pl.DataFrame:
    ctx.check_team(team_id)
    rows = ctx.table("org_matchups").filter(pl.col("team_id") == team_id)
    if patch is not None and rows.filter(pl.col("patch") == patch).is_empty():
        raise AdviceError(
            "UNKNOWN_PATCH", f"{ctx.team_names[team_id]} played no games on patch {patch}"
        )
    return rows


def org_report(ctx: Context, team_id: str, patch: str | None = None) -> dict[str, Any]:
    """Everything the Orgs screen shows for one org over the patch window."""
    all_rows = _check(ctx, team_id, patch)
    rows = _window(all_rows, patch)
    patches = (
        all_rows.filter(pl.col("patch").is_not_null())
        .select("patch")
        .unique()
        .sort(patch_ordinal(pl.col("patch")), descending=True)["patch"]
        .to_list()
    )
    total = _summary(_sum(rows, []).row(0, named=True))
    sides = {r["side"]: _summary(r) for r in _sum(rows, ["side"]).to_dicts()}
    h2h = []
    for r in _sum(rows, ["opp_id"]).sort("games", descending=True).to_dicts():
        side_rows = _sum(rows.filter(pl.col("opp_id") == r["opp_id"]), ["side"]).to_dicts()
        h2h.append(
            {
                "opp_id": r["opp_id"],
                "opp": ctx.team_names.get(r["opp_id"], r["opp_id"]),
                **_summary(r),
                "blue": {
                    s["side"]: {"games": int(s["games"]), "wins": int(s["wins"])} for s in side_rows
                }.get("blue", {"games": 0, "wins": 0}),
                "red": {
                    s["side"]: {"games": int(s["games"]), "wins": int(s["wins"])} for s in side_rows
                }.get("red", {"games": 0, "wins": 0}),
            }
        )
    return {
        "team_id": team_id,
        "team": ctx.team_names[team_id],
        "patch": patch,
        "patches": patches,
        "record": total,
        "sides": {s: sides.get(s, _summary({c: 0 for c in SUMS})) for s in ("blue", "red")},
        "roster": _roster(ctx, team_id, patch),
        "identity": _identity(ctx, team_id) if patch is None else None,
        "picks": _champions(ctx, team_id, patch, "picks"),
        "bans": _champions(ctx, team_id, patch, "bans_by_team"),
        "signature_picks": signature_picks(ctx, team_id, set(), drop_locked=False, patch=patch),
        "head_to_head": h2h,
    }


def _roster(ctx: Context, team_id: str, patch: str | None) -> list[dict[str, Any]]:
    """Most-played player per role in the window."""
    rows = _window(ctx.table("org_rosters").filter(pl.col("team_id") == team_id), patch)
    per = (
        rows.group_by("role", "player_id", "player_name")
        .agg(pl.col("games").sum())
        .sort("games", descending=True)
    )
    out = []
    for role in ROLES:
        top = per.filter(pl.col("role") == role).head(1).to_dicts()
        if top:
            out.append(
                {"role": role, "player": top[0]["player_name"], "games": int(top[0]["games"])}
            )
    return out


def _identity(ctx: Context, team_id: str) -> dict[str, Any] | None:
    """All-patch identity numbers that need per-game detail (lead conversion, comebacks, grubs)."""
    rows = ctx.table("team_identity").filter(pl.col("team_id") == team_id).to_dicts()
    if not rows:
        return None
    r = rows[0]
    lead, behind = snowball_parts(r).values()  # their n = games led / trailed at 15:00 (H3)
    return {
        # The raw record behind lead_n / behind_n (D-157), not the patch-weighted gold rate.
        "lead_conversion": round(lead["rate"], 4) if lead else None,
        "comeback_rate": round(behind["rate"], 4) if behind else None,
        "grub_share": r.get("grub_share"),
        "dragon_share": r.get("dragon_share"),
        "blind_pick_share": r.get("blind_pick_share"),
        "n": int(r.get("n") or 0),
        "lead_n": lead["n"] if lead else None,
        "behind_n": behind["n"] if behind else None,
    }


def _champions(ctx: Context, team_id: str, patch: str | None, col: str) -> list[dict[str, Any]]:
    """Top champions the org picked (`picks`) or banned (`bans_by_team`) in the window, with n."""
    rows = (
        _window(ctx.table("team_champion_stats").filter(pl.col("team_id") == team_id), patch)
        .group_by("champion")
        .agg(pl.col(col).sum().alias("n"), pl.col("wins").sum())
        .filter(pl.col("n") > 0)
        .sort("n", descending=True)
        .head(TOP_CHAMPIONS)
    )
    out = []
    for r in rows.to_dicts():
        item = {"champion": r["champion"], "n": int(r["n"])}
        if col == "picks":
            item["wins"] = int(r["wins"])
        out.append(item)
    return out


def matchup_detail(
    ctx: Context, team_id: str, opp_id: str, patch: str | None = None
) -> dict[str, Any]:
    """One head-to-head: per-patch split and both sides' most-picked champions in the matchup."""
    rows = _window(_check(ctx, team_id, patch), patch)
    ctx.check_team(opp_id)
    rows = rows.filter(pl.col("opp_id") == opp_id)
    if rows.is_empty():
        raise AdviceError(
            "NO_MATCHUP", f"{ctx.team_names[team_id]} never played {ctx.team_names[opp_id]}"
        )
    per_patch = [
        {"patch": r["patch"], "games": int(r["games"]), "wins": int(r["wins"])}
        for r in _sum(rows, ["patch"])
        .filter(pl.col("patch").is_not_null())
        .sort(patch_ordinal(pl.col("patch")), descending=True)
        .to_dicts()
    ]
    champs = _window(ctx.table("h2h_champions"), patch)

    def top(team: str, opp: str) -> list[dict[str, Any]]:
        sel = (
            champs.filter(pl.col("team_id") == team, pl.col("opp_id") == opp)
            .group_by("champion")
            .agg(pl.col("picks", "wins").sum())
            .sort(["picks", "wins"], descending=True)
            .head(5)
        )
        return [
            {"champion": r["champion"], "picks": int(r["picks"]), "wins": int(r["wins"])}
            for r in sel.to_dicts()
        ]

    return {
        "team_id": team_id,
        "opp_id": opp_id,
        "opp": ctx.team_names[opp_id],
        "patch": patch,
        "summary": _summary(_sum(rows, []).row(0, named=True)),
        "per_patch": per_patch,
        "our_champions": top(team_id, opp_id),
        "their_champions": top(opp_id, team_id),
    }
