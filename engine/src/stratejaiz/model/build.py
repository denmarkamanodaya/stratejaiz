"""Silver build: var/bronze -> var/silver (P2). IO edge around the pure `silver` and `roles` code.

The whole layer is rebuilt when the bronze manifest or the silver code changes, and skipped
otherwise (key stored in `var/manifest.json` under `silver`).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from pathlib import Path
from typing import Any

import polars as pl

from stratejaiz.model import roles, silver, zones

ROLE_ITERATIONS = 3  # D-66
CHECK_GAMES = 20
CHECK_SEED = 20261123


def _code_key(bronze_layer: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps(bronze_layer, sort_keys=True).encode())
    for module in (silver, roles, zones):
        digest.update(Path(module.__file__ or "").read_bytes())
    digest.update(Path(__file__).read_bytes())
    return digest.hexdigest()[:16]


def _write(frame: pl.DataFrame, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    frame.write_parquet(tmp, compression="zstd")
    os.replace(tmp, path)
    return frame.height


def participants(final_box: pl.DataFrame, assigned: pl.DataFrame) -> pl.DataFrame:
    """Played participants with their inferred role and confidence."""
    return final_box.filter(pl.col("played")).join(
        assigned.select("game_id", "player_id", "role", "role_conf"),
        on=["game_id", "player_id"],
        how="left",
    ).select(
        "game_id", "series_id", "team_id", "team_name", "side", "player_id", "player_name",
        "champion", "role", "role_conf", "won", "kills", "deaths", "assists", "total_gold",
        "xp", "damage_dealt", "damage_taken", "vision_score", "minion_kills", "neutral_kills",
    )  # fmt: skip


def fearless_check(draft_df: pl.DataFrame, parts: pl.DataFrame) -> dict[str, Any]:
    """Hard-Fearless validation (D-16) and draft replay vs champions actually played."""
    clash = draft_df.filter(
        pl.col("picks").list.set_intersection(pl.col("fearless_locked")).list.len() > 0
    )
    played = parts.group_by("game_id").agg(pl.col("champion").sort().alias("played"))
    replay = draft_df.select("game_id", pl.col("picks").list.sort()).join(played, on="game_id")
    mismatch = replay.filter(pl.col("picks") != pl.col("played"))
    multi = draft_df.group_by("series_id").len().filter(pl.col("len") > 1).height
    return {
        "multi_game_series": multi,
        "games_with_locked_repeat": clash["game_id"].to_list(),
        "games_draft_vs_played_mismatch": mismatch["game_id"].to_list(),
    }


def role_check_sheet(parts: pl.DataFrame, games_df: pl.DataFrame) -> str:
    """Markdown sheet of 20 seeded random games for the owner's hand check (stays in var/)."""
    ids = sorted(games_df["game_id"].to_list())
    picked = random.Random(CHECK_SEED).sample(ids, min(CHECK_GAMES, len(ids)))
    order = {r: i for i, r in enumerate(roles.ROLES)}
    lines = ["# Role hand check (P2 exit: >= 19/20 games fully correct)", ""]
    for n, game_id in enumerate(picked, 1):
        game = games_df.filter(pl.col("game_id") == game_id).row(0, named=True)
        lines.append(f"## {n}. {game['blue_team']} vs {game['red_team']} "
                     f"(game {game['game_number']}, patch {game['patch']})")  # fmt: skip
        lines += ["", "| Team | Role | Player | Champion | conf |", "|---|---|---|---|---|"]
        rows = parts.filter(pl.col("game_id") == game_id).to_dicts()
        rows.sort(key=lambda r: (r["side"] != "blue", order.get(r["role"], 9)))
        for r in rows:
            lines.append(f"| {r['team_name']} | {r['role']} | {r['player_name']} | "
                         f"{r['champion']} | {r['role_conf']:.1f} |")  # fmt: skip
        lines += ["", "Correct? yes / no:", ""]
    return "\n".join(lines)


def build_silver(var_dir: Path, meta_games: pl.DataFrame) -> dict[str, Any]:
    """Build every silver table from bronze. Returns the silver report (counts only)."""
    manifest_path = var_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    key = _code_key(manifest.get("bronze", {}))
    silver_dir = var_dir / "silver"
    if manifest.get("silver", {}).get("key") == key and (silver_dir / "report.json").exists():
        return {"skipped": True, **json.loads((silver_dir / "report.json").read_text())}

    bronze = {t: pl.read_parquet(var_dir / "bronze" / t / "*.parquet")
              for t in ("final_box", "events", "player_snapshots", "draft")}  # fmt: skip
    excluded_why = silver.excluded_games(bronze["final_box"], bronze["events"])
    excluded = excluded_why.select("game_id")
    final_box, events, snaps, draft = (
        frame.join(excluded, on="game_id", how="anti") for frame in bronze.values()
    )

    games_df = silver.games(final_box, meta_games)
    purchases_df = silver.purchases(events)
    features = roles.role_features(events, purchases_df, final_box.filter(pl.col("played")))
    assigned = roles.infer_roles(features, iterations=ROLE_ITERATIONS)
    parts = participants(final_box, assigned)
    objectives_df = silver.objectives(events)
    frames_df = silver.frames(games_df, parts, snaps, events)
    tables = {
        "games": games_df,
        "participants": parts,
        "purchases": purchases_df,
        "objectives": objectives_df,
        "kills": silver.kills(events),
        "frames": frames_df,
        "team_frames": silver.team_frames(games_df, frames_df, objectives_df),
        "series_draft": silver.series_draft(games_df, draft),
    }
    rows = {name: _write(frame, silver_dir / f"{name}.parquet") for name, frame in tables.items()}
    distinct = parts.group_by("game_id", "team_id").agg(pl.col("role").n_unique().alias("n"))
    report = {
        "rows": rows,
        "excluded_games": [f"{g}:{r}" for g, r in excluded_why.rows()],
        "team_games_without_5_distinct_roles": distinct.filter(pl.col("n") != 5).height,
        "role_share": roles.main_role_share(assigned),
        "role_conf_below_2": round(float((assigned["role_conf"] < 2).mean() or 0.0), 4),
        "fearless": fearless_check(tables["series_draft"], parts),
    }
    (silver_dir / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (silver_dir / "role_check.md").write_text(role_check_sheet(parts, games_df), encoding="utf-8")
    manifest["silver"] = {"key": key, "rows": rows}
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, manifest_path)
    return {"skipped": False, **report}
