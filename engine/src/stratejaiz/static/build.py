"""Static build: Data Dragon per game patch -> var/static/*.parquet + join report (P3). IO edge.

Outputs:
- `items.parquet`: patch, ddragon_version, item_key, name, cost, class, tags, recipe, image;
- `champions.parquet`: patch, ddragon_version, champion_key, name, damage type, Q/W/E/R cooldowns;
- `item_map.parquet` / `champion_map.parquet`: GRID name per patch -> Data Dragon row;
- `report.json`: unmatched GRID names per patch (exit criterion: none).
Icons for the newest patch in use go to `var/ddragon/<version>/img/`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl

from stratejaiz.static.aliases import canonical, normalize
from stratejaiz.static.champions import champion_rows
from stratejaiz.static.ddragon import DDragon, patch_key, version_for_patch
from stratejaiz.static.items import item_rows


def _grid_names(silver_dir: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    games = pl.read_parquet(silver_dir / "games.parquet").select("game_id", "patch")
    items = (
        pl.read_parquet(silver_dir / "purchases.parquet")
        .filter(pl.col("item").is_not_null())
        .join(games, on="game_id")
        .group_by("patch", pl.col("item").alias("grid_name"))
        .len("n")
    )
    picks = pl.read_parquet(silver_dir / "participants.parquet").select("game_id", "champion")
    bans = (
        pl.read_parquet(silver_dir / "series_draft.parquet")
        .select("game_id", pl.col("bans").alias("champion"))
        .explode("champion")
    )
    champs = (
        pl.concat([picks, bans])
        .filter(pl.col("champion").is_not_null(), pl.col("champion") != "")
        .join(games, on="game_id")
        .group_by("patch", pl.col("champion").alias("grid_name"))
        .len("n")
    )
    return items, champs


def _join(grid: pl.DataFrame, table: pl.DataFrame, key: str) -> pl.DataFrame:
    norm = grid.with_columns(
        name_norm=pl.col("grid_name").map_elements(canonical, return_dtype=pl.String)
    )
    return norm.join(table, on=["patch", "name_norm"], how="left").select(
        "patch",
        "grid_name",
        "n",
        key,
        *[c for c in table.columns if c not in {"patch", "name_norm", key}],
    )


def build_static(var_dir: Path, ddragon: DDragon) -> dict[str, Any]:
    """Fetch (or read cached) Data Dragon for every patch in silver and join GRID names."""
    silver_dir, out = var_dir / "silver", var_dir / "static"
    grid_items, grid_champs = _grid_names(silver_dir)
    patches = sorted({p for p in grid_items["patch"].to_list() if p}, key=patch_key)
    versions = ddragon.versions()
    item_frames, champ_frames, used = [], [], {}
    for patch in patches:
        version = version_for_patch(patch, versions)
        used[patch] = version
        meta = {"patch": patch, "ddragon_version": version}
        item_frames.append(
            pl.DataFrame([meta | r for r in item_rows(ddragon.data(version, "item")["data"])])
        )
        champ_frames.append(
            pl.DataFrame([meta | r for r in champion_rows(ddragon.data(version, "championFull"))])
        )
    items = pl.concat(item_frames, how="diagonal_relaxed")
    champs = pl.concat(champ_frames, how="diagonal_relaxed")
    item_map = _join(grid_items.filter(pl.col("patch").is_not_null()), items, "item_key")
    champ_map = _join(grid_champs.filter(pl.col("patch").is_not_null()), champs, "champion_key")

    out.mkdir(parents=True, exist_ok=True)
    for name, frame in (("items", items), ("champions", champs), ("item_map", item_map),
                        ("champion_map", champ_map)):  # fmt: skip
        frame.write_parquet(out / f"{name}.parquet", compression="zstd")

    newest = used[patches[-1]]
    icons = _fetch_icons(ddragon, newest, item_map, champ_map, items, champs)
    unmatched_items = item_map.filter(pl.col("item_key").is_null())
    unmatched_champs = champ_map.filter(pl.col("champion_key").is_null())
    report = {
        "patches": len(patches),
        "versions": used,
        "exact_versions": sum(patch_key(v)[:2] == patch_key(p)[:2] for p, v in used.items()),
        "grid_item_names": item_map["grid_name"].n_unique(),
        "grid_champion_names": champ_map["grid_name"].n_unique(),
        "unmatched_items": sorted(
            f"{p}:{n}" for p, n in unmatched_items.select("patch", "grid_name").rows()
        ),
        "unmatched_champions": sorted(
            f"{p}:{n}" for p, n in unmatched_champs.select("patch", "grid_name").rows()
        ),
        "items_without_class_or_cost": item_map.filter(
            pl.col("item_key").is_not_null()
            & (pl.col("class").is_null() | pl.col("cost").is_null())
        )["grid_name"]
        .unique()
        .to_list(),
        "class_counts": dict(item_map.unique("grid_name").group_by("class").len().rows()),
        "icon_version": newest,
        "icons": icons,
    }
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


MINIMAP = "map11.png"  # Summoner's Rift minimap (owner yes 2026-11-23, updates D-38)


def _fetch_icons(
    ddragon: DDragon,
    version: str,
    item_map: pl.DataFrame,
    champ_map: pl.DataFrame,
    items: pl.DataFrame,
    champs: pl.DataFrame,
) -> int:
    """Cache icons (newest patch in use) for every GRID item and champion, each champion's
    ultimate icon, and the Summoner's Rift minimap. Returns the count."""
    wanted_items = {normalize(n) for n in item_map["grid_name"].unique().to_list()}
    wanted_champs = {normalize(n) for n in champ_map["grid_name"].unique().to_list()}
    files = [
        ("item", f)
        for f in items.filter(
            pl.col("ddragon_version") == version, pl.col("name_norm").is_in(wanted_items)
        )["image"]
    ]
    ours = champs.filter(
        pl.col("ddragon_version") == version, pl.col("name_norm").is_in(wanted_champs)
    )
    files += [("champion", f) for f in ours["image"]]
    files += [("spell", f) for f in ours["r_image"]]
    files.append(("map", MINIMAP))
    for group, filename in files:
        if filename:
            ddragon.image(version, group, filename)
    return len(files)
