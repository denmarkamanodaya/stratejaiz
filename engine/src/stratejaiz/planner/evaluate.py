"""Doubly robust (DR) option values, overlap guard and regret (P6 task 7). Pure numpy.

For units i with observed action a_i, outcome y_i, behaviour propensities pi_i(a) and an outcome
model q_i(a):

    V(a) = mean_i [ q_i(a) + 1[a_i = a] / pi_i(a) * (y_i - q_i(a)) ]

Consistent if either the outcome model or the propensities are right. Guard: an option is only
returned when pi(a | query state) >= 0.05 and at least 15 units took it; weights are clipped at
20. Intervals: bootstrap over groups (series). Given the outcome model's input (`score`), q is
refit inside every replicate, so the interval also covers the outcome model's fitting error; the
propensities stay fixed (M7 is trained once on all pro data, not on these units). Associations
from similar pro states, not causes.

The planner passes y_i = the change in win chance over the next 3 minutes (H8), so V(a) is the
expected change after option a, which the caller adds to the query state's own win chance.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MIN_PROPENSITY = 0.05
MIN_N = 15
MAX_WEIGHT = 20.0
BOOTSTRAP = 200
CI = (0.05, 0.95)
SEED = 20261123


@dataclass(frozen=True, slots=True)
class OptionValue:
    """DR value of one option at the query state, with support."""

    action: int
    value: float
    ci90: tuple[float, float]
    n: int
    propensity: float


def dr_matrix(y: np.ndarray, a: np.ndarray, prop: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Per-unit DR scores (n, K); the column mean is V(a)."""
    k = q.shape[1]
    took = a[:, None] == np.arange(k)[None, :]
    weight = np.minimum(1.0 / np.clip(prop, 1e-9, None), MAX_WEIGHT)
    return q + took * weight * (y[:, None] - q)


def dr_values(
    y: np.ndarray,
    a: np.ndarray,
    prop: np.ndarray,
    q: np.ndarray,
    groups: np.ndarray,
    query_prop: np.ndarray,
    rng: np.random.Generator | None = None,
    score: np.ndarray | None = None,
) -> list[OptionValue]:
    """DR value per option that passes the overlap guard, with a 90% group-bootstrap interval.

    `score`: the outcome model's input (see `linear_outcome_model`). When given, q is refit on
    every bootstrap replicate (L10); when None, q is held fixed and the interval covers only the
    resampling of the units. The same replicates serve every option.
    """
    rng = rng or np.random.default_rng(SEED)
    k = q.shape[1]
    supported = [
        action
        for action in range(k)
        if (a == action).sum() >= MIN_N and query_prop[action] >= MIN_PROPENSITY
    ]
    if not supported:
        return []
    scores = dr_matrix(y, a, prop, q)
    uniq, inverse = np.unique(groups, return_inverse=True)
    members = [np.where(inverse == g)[0] for g in range(len(uniq))]
    boots = np.empty((BOOTSTRAP, k))
    for b in range(BOOTSTRAP):
        pick = rng.integers(0, len(uniq), len(uniq))
        idx = np.concatenate([members[g] for g in pick])
        if score is None:
            boots[b] = scores[idx].mean(axis=0)
        else:
            q_b = linear_outcome_model(score[idx], y[idx], a[idx], k)
            boots[b] = dr_matrix(y[idx], a[idx], prop[idx], q_b).mean(axis=0)
    lo, hi = np.quantile(boots, CI, axis=0)
    return [
        OptionValue(
            action,
            float(scores[:, action].mean()),
            (float(lo[action]), float(hi[action])),
            int((a == action).sum()),
            float(query_prop[action]),
        )
        for action in supported
    ]


def regret(values: list[OptionValue], taken: int) -> float | None:
    """Best supported value minus the taken option's value (None if the taken one is
    unsupported)."""
    by_action = {v.action: v.value for v in values}
    if taken not in by_action or not by_action:
        return None
    return max(by_action.values()) - by_action[taken]


def linear_outcome_model(score: np.ndarray, y: np.ndarray, a: np.ndarray, k: int) -> np.ndarray:
    """q_i(a) = alpha_a + beta_a * score_i fitted on units that took a (n >= 15); others get the
    pooled fit. `score` is a state summary such as logit(M1)."""
    design = np.column_stack([np.ones_like(score), score])
    pooled, *_ = np.linalg.lstsq(design, y, rcond=None)
    q = np.empty((len(y), k))
    for action in range(k):
        took = a == action
        coef = pooled
        if took.sum() >= MIN_N:
            coef, *_ = np.linalg.lstsq(design[took], y[took], rcond=None)
        q[:, action] = design @ coef
    return q
