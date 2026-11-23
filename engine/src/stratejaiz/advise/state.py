"""Build M1/M3 state vectors from coach-friendly inputs (P7). Pure.

A state is "even" unless overridden: all diffs 0, no objectives, our side and the current season.
Overrides use the same names as the features (gold_diff, kills_diff, dragons_own, ...).
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from stratejaiz.advise.context import AdviceError
from stratejaiz.ml.features import FEATURE_NAMES

OVERRIDABLE = frozenset(FEATURE_NAMES) - {"t", "side_blue", "season16"}


def state_vector(t: int, side: str, overrides: Mapping[str, float] | None = None) -> np.ndarray:
    """One state in FEATURE_NAMES order for our team at clock `t` (seconds)."""
    values = dict.fromkeys(FEATURE_NAMES, 0.0)
    values.update(t=float(t), side_blue=1.0 if side == "blue" else 0.0, season16=1.0)
    for key, value in (overrides or {}).items():
        if key not in OVERRIDABLE:
            raise AdviceError("BAD_OVERRIDE", f"cannot override {key}")
        values[key] = float(value)
    return np.array([values[n] for n in FEATURE_NAMES])


def even_states(times: list[int], side: str) -> np.ndarray:
    """Even states for a list of clocks (the WP header of the timeline)."""
    return np.vstack([state_vector(t, side) for t in times])
