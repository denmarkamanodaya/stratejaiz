"""Team x 30 s state vectors from silver team_frames (P5 task 1, docs/03-models.md). Pure.

One row per team per frame, seen from that team: own counts, enemy counts and diffs. Label =
the team won. Group key = series id (no frame of a series is in both train and test).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import polars as pl

from stratejaiz.stats.core import HALF_LIFE_PATCHES, patch_ordinal

HOLDOUT_FROM_PATCH = "16.7"
SOUL_POINT_DRAGONS = 3

# Feature name -> monotonic constraint (+1: more never lowers WP, -1: never raises, 0: free).
FEATURES: dict[str, int] = {
    "t": 0,
    "gold_diff": 1,
    "xp_diff": 1,
    "kills_diff": 1,
    "towers_diff": 1,
    "plates_diff": 1,
    "inhibs_diff": 1,
    "dragons_own": 1,
    "dragons_enemy": -1,
    "soul_point_own": 1,
    "soul_point_enemy": -1,
    "grubs_diff": 1,
    "herald_diff": 1,
    "baron_own": 1,
    "baron_enemy": -1,
    "elder_own": 1,
    "elder_enemy": -1,
    "side_blue": 0,
    "season16": 0,  # plates and objectives changed between seasons (D-67)
}
FEATURE_NAMES = list(FEATURES)


def state_frame(team_frames: pl.DataFrame, games: pl.DataFrame) -> pl.DataFrame:
    """Join each team frame to the enemy's frame at the same t; add features, label and keys."""
    g = games.select("game_id", "series_id", "patch", "blue_team_id", "winner_team_id")
    own = team_frames.join(g, on="game_id").filter(pl.col("patch").is_not_null())
    enemy = team_frames.select(
        "game_id",
        "t",
        pl.col("team_id").alias("enemy_id"),
        *[
            pl.col(c).alias(f"e_{c}")
            for c in (
                "gold",
                "xp",
                "kills",
                "towers",
                "plates",
                "inhibs",
                "dragons",
                "grubs",
                "herald",
                "baron_on",
                "elder_on",
            )
        ],
    )
    both = own.join(enemy, on=["game_id", "t"]).filter(pl.col("team_id") != pl.col("enemy_id"))
    return (
        both.with_columns(
            gold_diff=pl.col("gold") - pl.col("e_gold"),
            xp_diff=pl.col("xp") - pl.col("e_xp"),
            kills_diff=pl.col("kills") - pl.col("e_kills"),
            towers_diff=pl.col("towers") - pl.col("e_towers"),
            plates_diff=pl.col("plates") - pl.col("e_plates"),
            inhibs_diff=pl.col("inhibs") - pl.col("e_inhibs"),
            dragons_own=pl.col("dragons"),
            dragons_enemy=pl.col("e_dragons"),
            soul_point_own=(pl.col("dragons") >= SOUL_POINT_DRAGONS).cast(pl.Int8),
            soul_point_enemy=(pl.col("e_dragons") >= SOUL_POINT_DRAGONS).cast(pl.Int8),
            grubs_diff=pl.col("grubs") - pl.col("e_grubs"),
            herald_diff=pl.col("herald") - pl.col("e_herald"),
            baron_own=pl.col("baron_on").cast(pl.Int8),
            baron_enemy=pl.col("e_baron_on").cast(pl.Int8),
            elder_own=pl.col("elder_on").cast(pl.Int8),
            elder_enemy=pl.col("e_elder_on").cast(pl.Int8),
            side_blue=(pl.col("team_id") == pl.col("blue_team_id")).cast(pl.Int8),
            season16=pl.col("patch").str.starts_with("16.").cast(pl.Int8),
            label=(pl.col("team_id") == pl.col("winner_team_id")).cast(pl.Int8),
            patch_o=patch_ordinal(pl.col("patch")),
        )
        .select(
            "game_id",
            "series_id",
            "team_id",
            "enemy_id",
            "patch",
            "patch_o",
            *FEATURE_NAMES,
            "label",
        )
        .sort("game_id", "team_id", "t")
    )


def is_holdout(frame: pl.DataFrame, holdout_from: str = HOLDOUT_FROM_PATCH) -> np.ndarray:
    """Boolean mask of rows in the holdout: every series that has a game on `holdout_from` or
    later goes wholly to the holdout, so no series is in both train and test."""
    cut = pl.DataFrame({"p": [holdout_from]}).select(patch_ordinal(pl.col("p"))).item()
    newest = pl.col("patch_o").max().over("series_id")
    return frame.select(newest >= cut).to_series().to_numpy()


def decay_weights(patch_o: np.ndarray, ref: int | None = None) -> np.ndarray:
    """Patch-decay sample weights, half-life 3 patches from `ref` (default: newest present)."""
    ref = int(patch_o.max()) if ref is None else ref
    return np.power(0.5, np.abs(ref - patch_o) / HALF_LIFE_PATCHES)


def matrix(frame: pl.DataFrame, names: Sequence[str] = FEATURE_NAMES) -> np.ndarray:
    """Feature matrix (float64) in `names` order."""
    return frame.select(names).to_numpy().astype(np.float64)


def monotonic_constraints(names: Sequence[str] = FEATURE_NAMES) -> list[int]:
    """Constraint per feature, in `names` order."""
    return [FEATURES[n] for n in names]


_SWAP = {
    "dragons_own": "dragons_enemy",
    "soul_point_own": "soul_point_enemy",
    "baron_own": "baron_enemy",
    "elder_own": "elder_enemy",
}
_SWAP.update({v: k for k, v in list(_SWAP.items())})
_NEGATE = {n for n in FEATURE_NAMES if n.endswith("_diff")}


def mirror(x: np.ndarray, names: Sequence[str] = FEATURE_NAMES) -> np.ndarray:
    """The same state seen by the other team: diffs negated, own/enemy swapped, side flipped."""
    idx = {n: i for i, n in enumerate(names)}
    out = x.copy()
    for name, i in idx.items():
        if name in _NEGATE:
            out[..., i] = -x[..., i]
        elif name in _SWAP:
            out[..., i] = x[..., idx[_SWAP[name]]]
        elif name == "side_blue":
            out[..., i] = 1 - x[..., i]
    return out
