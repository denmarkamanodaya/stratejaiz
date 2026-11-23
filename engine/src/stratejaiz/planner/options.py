"""Root options ranked by doubly robust value (P6 task 7 applied to a live state). Pure.

Units = the M3 neighbours of the query state. Outcome = their M1 three minutes later; action =
their primary action; propensities = M7 for each neighbour's own team; outcome model = a linear
fit on logit(M1 now) per action. Options failing the overlap guard are not returned (D-33).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from stratejaiz.ml.actions import ACTIONS
from stratejaiz.ml.features import FEATURE_NAMES
from stratejaiz.planner.engine import Engine
from stratejaiz.planner.evaluate import dr_values, linear_outcome_model
from stratejaiz.planner.legal import NOT_MOVES

K = 300
_T = FEATURE_NAMES.index("t")


@dataclass(frozen=True, slots=True)
class Option:
    """One ranked option: DR win probability after it, change vs now, interval, support."""

    action: str
    value: float
    dwp: float
    ci90: tuple[float, float]
    n: int
    propensity: float


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def root_options(engine: Engine, state: np.ndarray, our_team: str) -> list[Option]:
    """DR-ranked options at `state` for `our_team`, best first; guard failures left out."""
    rows, _ = engine.index.query(state, int(state[_T]), k=K)
    y, a = engine.wp_next[rows], engine.primary[rows]
    prop = engine.m7.predict(engine.x[rows], list(engine.team[rows]))
    q = linear_outcome_model(_logit(engine.wp[rows]), y, a, len(ACTIONS))
    query_prop = engine.m7.predict(state.reshape(1, -1), [our_team])[0]
    now = float(engine.m1.predict(state.reshape(1, -1))[0])
    values = dr_values(y, a, prop, q, engine.series[rows], query_prop)
    out = [
        Option(ACTIONS[v.action], v.value, v.value - now, v.ci90, v.n, v.propensity)
        for v in values
        if ACTIONS[v.action] not in NOT_MOVES
    ]
    return sorted(out, key=lambda o: o.value, reverse=True)
