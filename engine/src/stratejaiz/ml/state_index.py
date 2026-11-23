"""M3 state index: similar pro situations by standardised state, same clock +/- 60 s (P5 task 4).

All team-frames sit in one array sorted by clock, so a query slices the clock window with a
binary search and runs a brute-force distance in numpy (no extra library). Saved as one `.npz`
(the plan's "one file per minute bucket" is the same data, sliced at query time).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from stratejaiz.ml.features import FEATURE_NAMES, matrix

K_NEIGHBOURS = 50
CLOCK_WINDOW_S = 60


@dataclass
class StateIndex:
    """Standardised states (sorted by t) with their row keys."""

    x: np.ndarray  # (n, features) float32, standardised
    t: np.ndarray  # (n,) int, sorted
    row: np.ndarray  # (n,) int, row number in the state frame used to build the index
    mean: np.ndarray
    std: np.ndarray

    def standardise(self, states: np.ndarray) -> np.ndarray:
        return ((states - self.mean) / self.std).astype(np.float32)

    def query(
        self, state: np.ndarray, t: int, k: int = K_NEIGHBOURS, window_s: int = CLOCK_WINDOW_S
    ) -> tuple[np.ndarray, np.ndarray]:
        """Rows (state-frame row numbers) and distances of the k nearest states at t +/- 60 s."""
        lo, hi = np.searchsorted(self.t, [t - window_s, t + window_s + 1])
        if hi <= lo:
            return np.empty(0, dtype=np.int64), np.empty(0)
        cand = self.x[lo:hi]
        q = self.standardise(state.reshape(1, -1))[0]
        d = np.einsum("ij,ij->i", cand - q, cand - q)
        take = min(k, len(d))
        idx = np.argpartition(d, take - 1)[:take]
        idx = idx[np.argsort(d[idx])]
        return self.row[lo + idx], np.sqrt(d[idx])

    def save(self, path: Path) -> None:
        np.savez_compressed(path, x=self.x, t=self.t, row=self.row, mean=self.mean, std=self.std)

    @classmethod
    def load(cls, path: Path) -> StateIndex:
        z = np.load(path)
        return cls(z["x"], z["t"], z["row"], z["mean"], z["std"])


def build_index(states: pl.DataFrame) -> StateIndex:
    """Index every row of a state frame (row numbers refer to `states` as given)."""
    x = matrix(states, FEATURE_NAMES)
    mean, std = x.mean(axis=0), x.std(axis=0)
    std[std == 0] = 1.0
    t = states["t"].to_numpy()
    order = np.argsort(t, kind="stable")
    xs = ((x[order] - mean) / std).astype(np.float32)
    return StateIndex(xs, t[order], order.astype(np.int64), mean, std)
