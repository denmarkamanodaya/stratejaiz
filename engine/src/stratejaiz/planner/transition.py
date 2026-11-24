"""M6 transition model (P6 task 2, docs/03-models.md "M6"). Pure over the engine arrays.

Next state after (our action, their reply) = the query state plus the mean change over the next
3 minutes (x[t + 3 min] - x[t]) of the M3 neighbours that did that pair (H8). The query keeps its
own level (a what-if such as 1,500 gold behind stays behind unless the move changes it); only the
neighbours' movement is borrowed. With fewer than 15 such neighbours it falls back to "our
action, any reply" and flags it; below 15 even then, the move is pruned. The clock advances by
exactly 3 minutes; flags stay in [0, 1] and counts at or above 0.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from stratejaiz.ml.actions import HORIZON_S
from stratejaiz.ml.features import FEATURE_NAMES
from stratejaiz.planner.engine import Engine

MIN_N = 15
_T = FEATURE_NAMES.index("t")
# On/off states (buff up, soul point, side, season) and counts that cannot go below zero.
FLAGS = frozenset(
    {
        "soul_point_own",
        "soul_point_enemy",
        "baron_own",
        "baron_enemy",
        "elder_own",
        "elder_enemy",
        "side_blue",
        "season16",
    }
)
COUNTS = frozenset({"dragons_own", "dragons_enemy"})
_LOW = np.array([0.0 if n in FLAGS | COUNTS else -np.inf for n in FEATURE_NAMES])
_HIGH = np.array([1.0 if n in FLAGS else np.inf for n in FEATURE_NAMES])


@dataclass(frozen=True, slots=True)
class Transition:
    """Expected next state with its support."""

    state: np.ndarray | None  # None = pruned (n < 15 even after the fallback)
    n: int
    fallback: bool


NeighbourView = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]


def neighbour_view(engine: Engine, rows: np.ndarray) -> NeighbourView:
    """Our actions, their actions, next-state rows and the rows themselves for a neighbour set
    (rows without an enemy row or a next row are dropped)."""
    ok = (engine.next_row[rows] >= 0) & (engine.enemy_row[rows] >= 0)
    rows = rows[ok]
    return engine.own[rows], engine.own[engine.enemy_row[rows]], engine.next_row[rows], rows


def within_bounds(state: np.ndarray) -> np.ndarray:
    """`state` with flags clipped to [0, 1] and counts to at least 0 (diffs are free)."""
    return np.clip(state, _LOW, _HIGH)


def sample_mean(
    engine: Engine, view: NeighbourView, action: int, reply: int, state: np.ndarray
) -> Transition:
    """`state` moved by the mean 3-minute change of the neighbours that took `action` while the
    enemy took `reply`."""
    ours, theirs, nxt, rows = view
    mask = ours[:, action] & theirs[:, reply]
    fallback = False
    if mask.sum() < MIN_N:
        mask, fallback = ours[:, action], True
    n = int(mask.sum())
    if n < MIN_N:
        return Transition(None, n, fallback)
    change = (engine.x[nxt[mask]] - engine.x[rows[mask]]).mean(axis=0)
    moved = within_bounds(np.asarray(state, dtype=float) + change)
    moved[_T] = state[_T] + HORIZON_S
    return Transition(moved, n, fallback)
