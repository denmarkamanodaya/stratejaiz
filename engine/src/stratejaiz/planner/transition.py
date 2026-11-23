"""M6 transition model (P6 task 2, docs/03-models.md "M6"). Pure over the engine arrays.

Next state after (our action, their reply) = mean state 3 minutes later over the M3 neighbours
that did that pair. With fewer than 15 such neighbours it falls back to "our action, any reply"
and flags it; below 15 even then, the move is pruned.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from stratejaiz.planner.engine import Engine

MIN_N = 15


@dataclass(frozen=True, slots=True)
class Transition:
    """Expected next state with its support."""

    state: np.ndarray | None  # None = pruned (n < 15 even after the fallback)
    n: int
    fallback: bool


def neighbour_view(engine: Engine, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Our actions, their actions and next-state rows for a neighbour set (invalid rows dropped)."""
    ok = (engine.next_row[rows] >= 0) & (engine.enemy_row[rows] >= 0)
    rows = rows[ok]
    return engine.own[rows], engine.own[engine.enemy_row[rows]], engine.next_row[rows]


def sample_mean(
    engine: Engine, view: tuple[np.ndarray, np.ndarray, np.ndarray], action: int, reply: int
) -> Transition:
    """Mean next state over neighbours that took `action` while the enemy took `reply`."""
    ours, theirs, nxt = view
    mask = ours[:, action] & theirs[:, reply]
    fallback = False
    if mask.sum() < MIN_N:
        mask, fallback = ours[:, action], True
    n = int(mask.sum())
    if n < MIN_N:
        return Transition(None, n, fallback)
    return Transition(engine.x[nxt[mask]].mean(axis=0), n, fallback)
