"""Role inference v2 (P2, docs/phases/phase-2-silver-roles.md, task 3). Pure.

GRID has no role field. For each team-game we score all 120 ways to give its 5 players the
5 roles and keep the best. Per player and role the score adds:
- jungle: early neutral-monster kills before 10:00. GRID logs no ordinary camps: B-tier are
  scuttlers, A-tier are grubs, Herald and drakes, all jungler-dominated early;
- support: buying the support-item line (hand list until Data Dragon lands in P3);
- top/mid/bot: plates and outer/inner turrets taken in that lane before 14:00 (strongest),
  plus the share of early positions (2:00-14:00, base excluded) in that lane;
- every role: log P(role | champion), re-estimated EM-style from confident assignments.
`role_conf` = best total minus second-best total.
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from typing import Any

import numpy as np
import polars as pl

from stratejaiz.model.zones import LANE_OF_ZONE, zone_expr

ROLES = ("top", "jungle", "mid", "bot", "support")
LANES = ("top", "mid", "bot")
SUPPORT_ITEMS = frozenset({
    "World Atlas", "Runic Compass", "Bounty of Worlds", "Celestial Opposition",
    "Solstice Sleigh", "Bloodsong", "Dream Maker", "Zaz'Zak's Realmspike",
})  # fmt: skip
JUNGLE_WINDOW_S = 600
LANE_WINDOW_S = (120, 840)

W_CAMP = 1.5  # per early camp, capped at CAMP_CAP
CAMP_CAP = 8
W_SUPPORT = 12.0
W_STRUCTURE = 4.0  # per plate / turret in a lane
W_POSITION = 6.0  # times the lane share of early positions
W_PRIOR = 2.0  # times log P(role | champion)
PRIOR_SMOOTH = 1.0
CONFIDENT_MARGIN = 5.0

_PERMS = np.array(list(itertools.permutations(range(5))))
_CAMP_TYPES = ("player-killed-BTierNPC", "player-killed-ATierNPC")


def role_features(
    events: pl.DataFrame, purchases: pl.DataFrame, participants: pl.DataFrame
) -> pl.DataFrame:
    """One row per played participant with the evidence counts the scorer uses."""
    keys = ["game_id", "player_id"]
    camps = (
        events.filter(
            (pl.col("type").is_in(_CAMP_TYPES) | pl.col("type").str.contains("slayRiftScuttler"))
            & (pl.col("clock_s") < JUNGLE_WINDOW_S)
            & (pl.col("actor_type") == "player")
        )
        .group_by("game_id", pl.col("actor_id").alias("player_id"))
        .len("camps")
    )
    support = (
        purchases.filter(pl.col("kind") == "buy", pl.col("item").is_in(list(SUPPORT_ITEMS)))
        .select(keys)
        .unique()
        .with_columns(support=pl.lit(1))
    )
    lo, hi = LANE_WINDOW_S
    structures = (
        events.filter(pl.col("actor_type") == "player", pl.col("clock_s") < hi)
        .with_columns(
            lane=pl.coalesce(
                pl.col("type").str.extract(r"destroyTurretPlate(Top|Mid|Bot)").str.to_lowercase(),
                pl.when(pl.col("type") == "player-destroyed-tower").then(
                    pl.col("target_id").str.extract(r"turret-(top|mid|bot)-")
                ),
            )
        )
        .filter(pl.col("lane").is_not_null())
        .group_by("game_id", pl.col("actor_id").alias("player_id"))
        .agg(pl.col("lane").eq(lane).sum().alias(f"struct_{lane}") for lane in LANES)
    )
    positions = (
        events.filter(
            pl.col("actor_type") == "player",
            pl.col("clock_s").is_between(lo, hi),
            pl.col("x").is_not_null(),
        )
        .with_columns(
            lane=zone_expr(pl.col("x"), pl.col("y")).replace_strict(LANE_OF_ZONE, default=None)
        )
        .group_by("game_id", pl.col("actor_id").alias("player_id"))
        .agg(
            pl.len().alias("pos_n"),
            *(pl.col("lane").eq(lane).sum().alias(f"pos_{lane}") for lane in LANES),
        )
    )
    base = participants.select("game_id", "team_id", "player_id", "champion")
    out = base
    for frame in (camps, support, structures, positions):
        out = out.join(frame, on=keys, how="left")
    fill = ["camps", "support", "pos_n"] + [
        f"{k}_{lane}" for k in ("struct", "pos") for lane in LANES
    ]
    return out.with_columns(pl.col(c).fill_null(0) for c in fill).sort("game_id", "team_id")


def _evidence(row: dict[str, Any]) -> list[float]:
    """Prior-free score per role, in ROLES order."""
    total = max(row["pos_n"], 1)
    lane = {
        ln: W_STRUCTURE * row[f"struct_{ln}"] + W_POSITION * row[f"pos_{ln}"] / total
        for ln in LANES
    }
    return [
        lane["top"],
        W_CAMP * min(row["camps"], CAMP_CAP),
        lane["mid"],
        lane["bot"],
        W_SUPPORT * row["support"],
    ]


Prior = dict[tuple[str, str], float]


def _prior_logs(champion: str, prior: Prior | None) -> list[float]:
    if prior is None:
        return [0.0] * 5
    return [W_PRIOR * math.log(prior.get((champion, role), 1.0 / 5)) for role in ROLES]


def assign_roles(features: pl.DataFrame, prior: Prior | None = None) -> pl.DataFrame:
    """Best role assignment per team-game, with `role_conf` (best minus second-best total)."""
    out: dict[str, list[Any]] = defaultdict(list)
    for team in features.partition_by("game_id", "team_id", maintain_order=True):
        rows = team.to_dicts()
        if len(rows) != 5:
            continue  # excluded upstream (D-65); never guess
        scores = np.array([
            [e + p for e, p in zip(_evidence(r), _prior_logs(r["champion"], prior), strict=True)]
            for r in rows
        ])  # fmt: skip
        totals = scores[np.arange(5), _PERMS].sum(axis=1)
        order = np.argsort(totals)[::-1]
        best, margin = _PERMS[order[0]], float(totals[order[0]] - totals[order[1]])
        for i, r in enumerate(rows):
            out["game_id"].append(r["game_id"])
            out["player_id"].append(r["player_id"])
            out["champion"].append(r["champion"])
            out["role"].append(ROLES[best[i]])
            out["role_conf"].append(round(margin, 3))
    return pl.DataFrame(out, schema={"game_id": pl.String, "player_id": pl.String,
                                     "champion": pl.String, "role": pl.String,
                                     "role_conf": pl.Float64})  # fmt: skip


def estimate_prior(assigned: pl.DataFrame, min_conf: float = CONFIDENT_MARGIN) -> Prior:
    """P(role | champion) from confident assignments, Laplace-smoothed over the 5 roles."""
    counts = assigned.filter(pl.col("role_conf") >= min_conf).group_by("champion", "role").len()
    totals: dict[str, float] = defaultdict(float)
    cells: dict[tuple[str, str], float] = {}
    for champ, role, n in counts.iter_rows():
        cells[(champ, role)] = n
        totals[champ] += n
    prior: Prior = {}
    for champ, total in totals.items():
        for role in ROLES:
            prior[(champ, role)] = (cells.get((champ, role), 0) + PRIOR_SMOOTH) / (
                total + 5 * PRIOR_SMOOTH
            )
    return prior


def infer_roles(features: pl.DataFrame, iterations: int = 2) -> pl.DataFrame:
    """Uniform prior first, then `iterations` rounds of prior re-estimation (EM-style)."""
    assigned = assign_roles(features)
    for _ in range(iterations):
        assigned = assign_roles(features, estimate_prior(assigned))
    return assigned


def main_role_share(assigned: pl.DataFrame, min_games: int = 5) -> dict[str, Any]:
    """Share of games each player spent in their most common role (players with n >= min_games).

    Returns the pooled share overall and per main role, and the players below 95 %.
    """
    per = assigned.group_by("player_id", "role").len()
    totals = (
        per.group_by("player_id")
        .agg(
            pl.col("len").sum().alias("n"),
            pl.col("len").max().alias("main_n"),
            pl.col("role").sort_by("len").last().alias("main_role"),
        )
        .filter(pl.col("n") >= min_games)
    )
    by_role = totals.group_by("main_role").agg(
        (pl.col("main_n").sum() / pl.col("n").sum()).round(4).alias("share"),
        pl.len().alias("players"),
    )
    low = totals.filter(pl.col("main_n") / pl.col("n") < 0.95)
    return {
        "players": totals.height,
        "pooled_share": round(totals["main_n"].sum() / max(totals["n"].sum(), 1), 4),
        "by_role": {r: (s, p) for r, s, p in by_role.sort("main_role").iter_rows()},
        "players_below_95": low.height,
    }
