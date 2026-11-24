"""Loads the gold-layer inputs from var/ (IO edge for P4)."""

from __future__ import annotations

from pathlib import Path

import polars as pl

from stratejaiz.stats.inputs import Silver


def load_silver(var_dir: Path) -> Silver:
    """Read silver tables, the bronze event slices (abilities, positions, wards, Herald, respawns,
    level-ups) and the static maps."""
    s, st = var_dir / "silver", var_dir / "static"
    read = {
        n: pl.read_parquet(s / f"{n}.parquet")
        for n in (
            "games",
            "participants",
            "purchases",
            "objectives",
            "kills",
            "frames",
            "team_frames",
            "series_draft",
        )
    }
    keep = read["games"].select("game_id")
    events = pl.scan_parquet(var_dir / "bronze" / "events" / "*.parquet")
    abilities = (
        events.filter(pl.col("type") == "player-used-ability")
        .select(
            "game_id",
            "clock_s",
            pl.col("actor_id").alias("player_id"),
            pl.col("target_id").str.extract(r"-(\w)$").alias("ability"),
        )
        .collect()
        .join(keep, on="game_id")
    )
    positions = (
        events.filter(
            pl.col("actor_type") == "player", pl.col("x").is_not_null(), ~pl.col("in_base")
        )
        .select("game_id", "clock_s", pl.col("actor_id").alias("player_id"), "x", "y")
        .collect()
        .join(keep, on="game_id")
    )

    def _item_used(name: str) -> pl.DataFrame:
        """Placements of a consumed item outside base (control wards, Eye of the Herald)."""
        return (
            events.filter(
                pl.col("type") == "player-lost-item",
                pl.col("target_name") == name,
                pl.col("x").is_not_null(),
                ~pl.col("in_base"),
            )
            .select(
                "game_id",
                "clock_s",
                pl.col("actor_id").alias("player_id"),
                pl.col("actor_team_id").alias("team_id"),
                "x",
                "y",
            )
            .collect()
            .join(keep, on="game_id")
        )

    wards = _item_used("Control Ward")
    heralds = _item_used("Eye of the Herald")
    respawns = (
        events.filter(pl.col("type") == "game-respawned-player")
        .select("game_id", "clock_s", pl.col("target_id").alias("player_id"))
        .collect()
        .join(keep, on="game_id")
    )
    level_ups = (
        events.filter(pl.col("type") == "player-completed-increaseLevel")
        .select("game_id", "clock_s", pl.col("actor_id").alias("player_id"))
        .collect()
        .join(keep, on="game_id")
    )
    draft = pl.read_parquet(var_dir / "bronze" / "draft" / "*.parquet").join(keep, on="game_id")
    item_map = pl.read_parquet(st / "item_map.parquet").select(
        "patch", "grid_name", "class", "cost"
    )
    champions = pl.read_parquet(st / "champion_map.parquet").select(
        "patch", pl.col("grid_name").alias("champion"), "damage_type", "r_cooldown"
    )
    return Silver(
        **read,
        draft=draft,
        abilities=abilities,
        positions=positions,
        wards=wards,
        heralds=heralds,
        respawns=respawns,
        level_ups=level_ups,
        item_map=item_map,
        champions=champions,
    )
