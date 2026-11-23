"""Vision report for one team (D-115, docs/design/vision-map-mock.html). Pure over the context.

Where the team places control wards in each Game plan phase, compared with the league: ward heat
by 500-unit hex, its favourite spots, gaps (spots the league wards that it rarely does), wards
per game, first control ward and wards per role. Every number carries n; counts are plain sums
over all games. Positions are turned from the team's own view to the side it plays (`side`).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, Context
from stratejaiz.model.zones import MAP_MAX, zone_of
from stratejaiz.stats.vision import LEAGUE

LOW_DATA_N = 10
PHASES = ("laning", "mid", "late")
MIN_HEX_SHARE = 0.002  # hexes below this share for both the team and the league are left out
GAP_LEAGUE_SHARE = 0.03  # a gap: the league puts 3%+ of its wards in the spot...
GAP_RATIO = 0.5  # ...and the team less than half of that
TOP_SPOTS = 6
GAP_MIN_WARDS = 30  # gaps need at least this many of the team's wards in the phase


def _shares(frame: pl.DataFrame, team: str, key: list[str]) -> pl.DataFrame:
    rows = frame.filter(pl.col("team_id") == team)
    total = rows["wards"].sum() or 1
    return rows.select(*key, "wards", (pl.col("wards") / total).alias("share"))


def _hexes(ctx: Context, team: str, phase: str, mirror: bool) -> list[dict[str, Any]]:
    h = ctx.table("ward_hexes").filter(pl.col("phase") == phase)
    mine = _shares(h, team, ["q", "r", "x", "y"])
    league = _shares(h, LEAGUE, ["q", "r", "x", "y"]).rename(
        {"wards": "league_wards", "share": "league_share"}
    )
    both = mine.join(league, on=["q", "r", "x", "y"], how="full", coalesce=True).fill_null(0)
    both = both.filter(
        (pl.col("share") >= MIN_HEX_SHARE) | (pl.col("league_share") >= MIN_HEX_SHARE)
    )
    out = []
    for r in both.to_dicts():
        x, y = (MAP_MAX - r["x"], MAP_MAX - r["y"]) if mirror else (r["x"], r["y"])
        out.append(
            {
                "x": round(x),
                "y": round(y),
                "wards": int(r["wards"]),
                "share": round(r["share"], 4),
                "league_share": round(r["league_share"], 4),
            }
        )
    return out


CELL = 1500  # spots are 1,500-unit cells of hexes, named by the nearest landmark
NEAR = 1900  # a landmark names a cell when its centre is this close
# Landmarks in the warding team's view (its own base in the blue corner); "own" = their side.
LANDMARKS: tuple[tuple[str, float, float], ...] = (
    ("dragon pit", 9900, 4500),
    ("Baron pit", 5000, 10400),
    ("their blue buff", 3870, 7920),
    ("their gromp", 2110, 8420),
    ("their wolves", 3780, 6440),
    ("their raptors", 6950, 5440),
    ("their red buff", 7780, 4010),
    ("their krugs", 8400, 2700),
    ("our blue buff", MAP_MAX - 3870, MAP_MAX - 7920),
    ("our gromp", MAP_MAX - 2110, MAP_MAX - 8420),
    ("our wolves", MAP_MAX - 3780, MAP_MAX - 6440),
    ("our raptors", MAP_MAX - 6950, MAP_MAX - 5440),
    ("our red buff", MAP_MAX - 7780, MAP_MAX - 4010),
    ("our krugs", MAP_MAX - 8400, MAP_MAX - 2700),
    ("mid river, top side", 6500, 8300),
    ("mid river, bot side", 8300, 6500),
)
ZONE_WORDS = {
    "jungle_blue_top": "their top-side jungle",
    "jungle_blue_bot": "their bot-side jungle",
    "jungle_red_top": "our top-side jungle",
    "jungle_red_bot": "our bot-side jungle",
    "base_blue": "their base",
    "base_red": "our base",
    "fountain": "fountain",
}


def spot_label(x: float, y: float) -> str:
    """Name of a spot in the warding team's view: nearest landmark, else its map zone."""
    name, lx, ly = min(LANDMARKS, key=lambda m: (m[1] - x) ** 2 + (m[2] - y) ** 2)
    if (lx - x) ** 2 + (ly - y) ** 2 <= NEAR**2:
        return f"near {name}"
    zone = zone_of(x, y) or "map"
    return ZONE_WORDS.get(zone, zone.replace("_", " "))


def _cell_shares(h: pl.DataFrame, team: str) -> pl.DataFrame:
    rows = h.filter(pl.col("team_id") == team).with_columns(
        cx=(pl.col("x") // CELL).cast(pl.Int64), cy=(pl.col("y") // CELL).cast(pl.Int64)
    )
    total = rows["wards"].sum() or 1
    return (
        rows.group_by("cx", "cy")
        .agg(
            pl.col("wards").sum(),
            ((pl.col("x") * pl.col("wards")).sum() / pl.col("wards").sum()).alias("mx"),
            ((pl.col("y") * pl.col("wards")).sum() / pl.col("wards").sum()).alias("my"),
        )
        .with_columns(share=pl.col("wards") / total)
    )


def _spots(
    ctx: Context, team: str, phase: str, n: int, mirror: bool
) -> tuple[list[dict], list[dict]]:
    h = ctx.table("ward_hexes").filter(pl.col("phase") == phase)
    mine = _cell_shares(h, team)
    league = _cell_shares(h, LEAGUE).rename(
        {"wards": "league_wards", "share": "league_share", "mx": "lx", "my": "ly"}
    )
    both = mine.join(league, on=["cx", "cy"], how="full", coalesce=True).fill_null(0)
    rows = []
    for r in both.to_dicts():
        x, y = (r["mx"], r["my"]) if r["wards"] else (r["lx"], r["ly"])
        rows.append(
            {
                "zone": f"{r['cx']}:{r['cy']}",
                "label": spot_label(x, y),
                "x": round(MAP_MAX - x if mirror else x),
                "y": round(MAP_MAX - y if mirror else y),
                "wards": int(r["wards"]),
                "share": round(r["share"], 4),
                "league_share": round(r["league_share"], 4),
                "low_data": int(r["wards"]) < LOW_DATA_N,
            }
        )
    seen: dict[str, int] = {}
    for r in sorted(rows, key=lambda r: -r["share"]):  # two cells near one landmark: number them
        seen[r["label"]] = seen.get(r["label"], 0) + 1
        if seen[r["label"]] > 1:
            r["label"] = f"{r['label']} ({seen[r['label']]})"
    spots = sorted((r for r in rows if r["wards"]), key=lambda r: -r["share"])[:TOP_SPOTS]
    gaps = sorted(
        (
            r
            for r in rows
            if r["league_share"] >= GAP_LEAGUE_SHARE and r["share"] < r["league_share"] * GAP_RATIO
        ),
        key=lambda r: r["share"] - r["league_share"],
    )
    return spots, (gaps if n >= GAP_MIN_WARDS else [])


def _summary(ctx: Context, team: str, phase: str) -> dict[str, Any] | None:
    s = ctx.table("ward_summary").filter(pl.col("team_id") == team, pl.col("phase") == phase)
    if not s.height:
        return None
    r = s.row(0, named=True)
    return {
        "wards": int(r["wards"]),
        "games": int(r["games"]),
        "per_game": round(r["wards"] / max(1, r["games"]), 2),
        "deep_share": round(r["deep"] / max(1, r["wards"]), 3),
        "first_s_p50": None if r["first_s_p50"] is None else round(r["first_s_p50"]),
        "first_n": int(r["first_n"] or 0),
    }


def _roles(ctx: Context, team: str) -> list[dict[str, Any]]:
    t = ctx.table("ward_roles")
    league = {
        r["role"]: r["wards"] / max(1, r["games"])
        for r in t.filter(pl.col("team_id") == LEAGUE).to_dicts()
    }
    mine = {r["role"]: r for r in t.filter(pl.col("team_id") == team).to_dicts()}
    out = []
    for role in ROLES:
        r = mine.get(role)
        games = int(r["games"]) if r else 0
        out.append(
            {
                "role": role,
                "per_game": round(r["wards"] / max(1, r["games"]), 2) if r else 0.0,
                "league_per_game": round(league.get(role, 0.0), 2),
                "games": games,
                "low_data": games < LOW_DATA_N,
            }
        )
    return out


def vision_report(ctx: Context, team_id: str, side: str) -> dict[str, Any]:
    """The team's ward habits by phase, oriented to the side it plays in this match."""
    ctx.check_team(team_id)
    mirror = side == "red"
    phases = []
    for phase in PHASES:
        mine, league = _summary(ctx, team_id, phase), _summary(ctx, LEAGUE, phase)
        n = mine["wards"] if mine else 0
        spots, gaps = _spots(ctx, team_id, phase, n, mirror)
        phases.append(
            {
                "phase": phase,
                "team": mine,
                "league": league,
                "low_data": n < LOW_DATA_N,
                "hexes": _hexes(ctx, team_id, phase, mirror) if n else [],
                "spots": spots,
                "gaps": gaps,
            }
        )
    return {
        "team_id": team_id,
        "team": ctx.team_names.get(team_id, team_id),
        "side": side,
        "phases": phases,
        "roles": _roles(ctx, team_id),
        "notes": [
            "Control wards placed (one is used up when placed); positions from match events.",
            "Counts over all games in the data; the league is every team together.",
        ],
    }
