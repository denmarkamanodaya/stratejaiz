"""Inputs for the gold layer: silver tables + static maps, and derived views shared by tables.

`Silver` holds frames only (loaded by `stats/build.py`); every function here is pure.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from stratejaiz.model.zones import zone_expr

LANE_ROLES = ("top", "jungle", "mid", "bot", "support")
MAP_DIAGONAL = 29600.0  # x + y at the red fountain corner; lane depth = (x + y) / MAP_DIAGONAL


@dataclass(frozen=True, slots=True)
class Silver:
    """Silver tables plus the bronze slices and static maps P4 needs."""

    games: pl.DataFrame
    participants: pl.DataFrame
    purchases: pl.DataFrame
    objectives: pl.DataFrame
    kills: pl.DataFrame
    frames: pl.DataFrame
    team_frames: pl.DataFrame
    series_draft: pl.DataFrame
    draft: pl.DataFrame  # bronze draft actions: game_id, seq, team_id, action, champion
    abilities: pl.DataFrame  # game_id, clock_s, player_id, ability (R casts only in GRID)
    positions: pl.DataFrame  # game_id, clock_s, player_id, x, y (event positions, base excluded)
    wards: pl.DataFrame  # game_id, clock_s, player_id, team_id, x, y (control wards placed, D-115)
    heralds: pl.DataFrame  # game_id, clock_s, player_id, team_id, x, y (Herald released, D-116)
    respawns: pl.DataFrame  # game_id, clock_s, player_id (player respawned, D-117)
    level_ups: pl.DataFrame  # game_id, clock_s, player_id (one row per level gained)
    item_map: pl.DataFrame  # patch, grid_name, class, cost
    champions: pl.DataFrame  # patch, champion, damage_type, r_cooldown


def subset(s: Silver, game_ids: list[str]) -> Silver:
    """The same inputs restricted to some games (per-game contributions for merging)."""
    keep = pl.DataFrame({"game_id": game_ids}, schema={"game_id": pl.String})
    per_game = {
        name: getattr(s, name).join(keep, on="game_id")
        for name in (
            "games",
            "participants",
            "purchases",
            "objectives",
            "kills",
            "frames",
            "team_frames",
            "series_draft",
            "draft",
            "abilities",
            "positions",
            "wards",
            "heralds",
            "respawns",
            "level_ups",
        )
    }
    return Silver(**per_game, item_map=s.item_map, champions=s.champions)


def players(s: Silver) -> pl.DataFrame:
    """Participants with patch, side, game number and duration attached."""
    g = s.games.select("game_id", "patch", "game_number", "duration_s", "blue_team_id")
    return s.participants.join(g, on="game_id").filter(pl.col("patch").is_not_null())


def lane_pairs(s: Silver) -> pl.DataFrame:
    """Each player with the enemy who played the same role in the same game."""
    p = players(s)
    enemy = p.select(
        "game_id",
        "role",
        pl.col("team_id").alias("enemy_team_id"),
        pl.col("player_id").alias("enemy_id"),
        pl.col("champion").alias("enemy"),
    )
    return p.join(enemy, on=["game_id", "role"]).filter(
        pl.col("team_id") != pl.col("enemy_team_id")
    )


def frame_at(s: Silver, t: int, cols: tuple[str, ...] = ("total_gold", "xp")) -> pl.DataFrame:
    """Per player values at clock `t` (seconds, a multiple of 30)."""
    return s.frames.filter(pl.col("t") == t).select("game_id", "player_id", *cols)


def completed_buys(s: Silver, classes: tuple[str, ...] = ("completed",)) -> pl.DataFrame:
    """First purchase of each item of the given classes per player-game, numbered in order."""
    p = players(s).select("game_id", "player_id", "patch", "champion", "role", "won")
    cls = s.item_map.select("patch", pl.col("grid_name").alias("item"), "class", "cost")
    buys = (
        s.purchases.filter(pl.col("kind") == "buy", pl.col("item").is_not_null())
        .join(p, on=["game_id", "player_id"])
        .join(cls, on=["patch", "item"])
        .filter(pl.col("class").is_in(list(classes)))
        .sort("clock_s")
        .unique(["game_id", "player_id", "item"], keep="first", maintain_order=True)
    )
    return buys.with_columns(order=pl.int_range(1, pl.len() + 1).over("game_id", "player_id"))


def lane_depth(x: pl.Expr, y: pl.Expr, side: pl.Expr) -> pl.Expr:
    """Depth toward the enemy base along any lane, 0 at own fountain and 1 at the enemy's.

    Every lane runs from the blue corner (0, 0) to the red corner, so x + y orders points along
    top, mid and bot alike.
    """
    blue = (x + y) / MAP_DIAGONAL
    return pl.when(side == "blue").then(blue).otherwise(1 - blue).clip(0, 1)


def zone_of_kill(s: Silver) -> pl.DataFrame:
    """Kills with killer and victim participant info (role, champion, side, patch)."""
    p = players(s).select("game_id", "player_id", "champion", "role", "side", "team_id", "patch")
    killer = p.rename({c: f"killer_{c}" for c in ("champion", "role", "side", "team_id")}).rename(
        {"player_id": "killer_id"}
    )
    victim = (
        p.drop("patch")
        .rename({c: f"victim_{c}" for c in ("champion", "role", "side", "team_id")})
        .rename({"player_id": "victim_id"})
    )
    return (
        s.kills.drop("killer_team_id", strict=False)
        .join(killer, on=["game_id", "killer_id"])
        .join(victim, on=["game_id", "victim_id"])
        .with_columns(zone=pl.coalesce("zone", zone_expr(pl.col("x"), pl.col("y"))))
    )


PHASE_CUTS = ((360, "0-6"), (840, "6-14"), (1200, "14-20"))  # end second (exclusive), label
LAST_PHASE = "20+"


def phase_of(clock: pl.Expr) -> pl.Expr:
    """Game phase label used by heatmaps and safe lines: 0-6, 6-14, 14-20, 20+ minutes."""
    (e1, l1), (e2, l2), (e3, l3) = PHASE_CUTS
    return (
        pl.when(clock < e1)
        .then(pl.lit(l1))
        .when(clock < e2)
        .then(pl.lit(l2))
        .when(clock < e3)
        .then(pl.lit(l3))
        .otherwise(pl.lit(LAST_PHASE))
    )


def phase_label(clock_s: float) -> str:
    """`phase_of` for one clock, without building a query (same cut points)."""
    return next((label for end, label in PHASE_CUTS if clock_s < end), LAST_PHASE)
