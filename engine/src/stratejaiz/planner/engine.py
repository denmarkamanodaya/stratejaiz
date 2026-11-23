"""Everything the planner needs at request time, loaded once from var/ (IO edge, P6).

Row-aligned arrays come from the P5 artefacts: the state matrix (from the M3 index), our action
labels (M4), the enemy's row and the same team's row 3 minutes later.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from stratejaiz.ml.actions import ACTIONS, HORIZON_S
from stratejaiz.ml.policy import Policy
from stratejaiz.ml.state_index import StateIndex
from stratejaiz.ml.winprob import WinProb

RECURRING = ("dragon", "baron")  # respawn: legal from the first spawn on
WINDOWED = {"grubs": "void_grub", "herald": "herald"}  # despawn: legal between first and last seen


@dataclass
class Engine:
    """Models, row-aligned state arrays and the gold tables used by plans and builds."""

    m1: WinProb
    m7: Policy
    index: StateIndex
    x: np.ndarray  # (n, features) raw states, row order of m3_rows
    own: np.ndarray  # (n, len(ACTIONS)) bool: this team's actions in the next 3 min
    primary: np.ndarray  # (n,) int: first action by priority (M7 target)
    wp: np.ndarray  # (n,) M1 now
    wp_next: np.ndarray  # (n,) M1 three minutes later (or the result)
    enemy_row: np.ndarray  # (n,) row of the other team at the same t (-1 if missing)
    next_row: np.ndarray  # (n,) row of the same team at t + 3 min (-1 if the game ended)
    team: np.ndarray  # (n,) team id per row
    series: np.ndarray  # (n,) series id per row
    game: np.ndarray  # (n,) game id per row
    label: np.ndarray  # (n,) 1 if this row's team won the game
    t: np.ndarray  # (n,) clock in seconds per row
    windows: dict[str, tuple[int, int | None]]
    gold: dict[str, pl.DataFrame]
    static_items: pl.DataFrame
    static_champions: pl.DataFrame


def _load_pickle(path: Path) -> Any:
    with path.open("rb") as fh:
        return pickle.load(fh)


def _offset_rows(
    rows: pl.DataFrame, left: list[str], right_t_shift: int, right_team: str
) -> np.ndarray:
    """For each row, the row whose team = `left` team column and whose t = t + `right_t_shift`."""
    keyed = rows.with_row_index("row")
    target = keyed.select(
        "game_id",
        pl.col("team_id").alias(right_team),
        (pl.col("t") - right_t_shift).alias("t"),
        pl.col("row").alias("hit"),
    )
    joined = keyed.join(target, left_on=left, right_on=["game_id", right_team, "t"], how="left")
    return joined.sort("row")["hit"].fill_null(-1).cast(pl.Int64).to_numpy()


def windows_from(objective_windows: pl.DataFrame) -> dict[str, tuple[int, int | None]]:
    """Legal clock window per objective action from the global observed first-kill windows."""
    glob = {
        r["objective"]: r for r in objective_windows.filter(pl.col("team_id") == "*").to_dicts()
    }
    out: dict[str, tuple[int, int | None]] = {}
    for action in RECURRING:
        out[action] = (int(glob[action]["earliest_s"]), None)
    for action, objective in WINDOWED.items():
        out[action] = (int(glob[objective]["earliest_s"]), int(glob[objective]["latest_s"]))
    return out


def load_engine(var_dir: Path) -> Engine:
    """Load the served models, align the state arrays and read the gold/static tables."""
    models = var_dir / "models"
    index = StateIndex.load(models / "m3_index.npz")
    rows = pl.read_parquet(models / "m3_rows.parquet")
    raw = np.empty_like(index.x, dtype=np.float64)
    raw[index.row] = index.x * index.std + index.mean
    labels = pl.read_parquet(models / "m4_labels.parquet").sort("row")
    lookup = {a: i for i, a in enumerate(ACTIONS)}
    newest = (
        pl.read_parquet(var_dir / "static" / "items.parquet")
        .select("ddragon_version")
        .unique()
        .sort("ddragon_version")
        .to_series()
        .to_list()
    )
    version = max(newest, key=lambda v: tuple(int(p) for p in v.split(".")))
    gold_dir = var_dir / "gold"
    gold = {
        name: pl.read_parquet(gold_dir / f"{name}.parquet")
        for name in (
            "build_paths",
            "item_lift",
            "item_timing",
            "power_spikes",
            "objective_windows",
            "champ_role_baseline",
        )
    }
    gold["spike_bumps"] = pl.read_parquet(models / "spike_bumps.parquet")
    return Engine(
        m1=_load_pickle(models / "m1.pkl"),
        m7=_load_pickle(models / "m7.pkl"),
        index=index,
        x=raw,
        own=labels.select(ACTIONS).to_numpy().astype(bool),
        primary=np.array([lookup[a] for a in labels["primary"].to_list()]),
        wp=labels["wp"].to_numpy(),
        wp_next=(labels["wp"] + labels["dwp"]).to_numpy(),
        enemy_row=_offset_rows(rows, ["game_id", "enemy_id", "t"], 0, "enemy_id"),
        next_row=_offset_rows(rows, ["game_id", "team_id", "t"], HORIZON_S, "team_id"),
        team=rows["team_id"].to_numpy(),
        series=rows["series_id"].to_numpy(),
        game=rows["game_id"].to_numpy(),
        label=rows["label"].to_numpy(),
        t=rows["t"].to_numpy(),
        windows=windows_from(gold["objective_windows"]),
        gold=gold,
        static_items=pl.read_parquet(var_dir / "static" / "items.parquet").filter(
            pl.col("ddragon_version") == version
        ),
        static_champions=pl.read_parquet(var_dir / "static" / "champions.parquet").filter(
            pl.col("ddragon_version") == version
        ),
    )
