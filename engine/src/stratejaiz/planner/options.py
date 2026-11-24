"""Root options ranked by doubly robust value (P6 task 7 applied to a live state). Pure.

Units = the M3 neighbours of the query state. Outcome = the change in their M1 over the next 3
minutes (M1 three minutes later minus M1 now); action = their primary action; propensities = M7
for each neighbour's own team; outcome model = a linear fit of that change on logit(M1 now) per
action, refit inside the bootstrap. Options failing the overlap guard are not returned (D-33).

Value after an option = M1 at the query state + the DR expected change (H8). The neighbours'
own win chance never enters the value, so a what-if state (say 1,500 gold behind at 15:00) is
measured from its own start, not from the similar states' average. `neighbour_distance` (mean
standardised distance to the neighbours) says how far those similar states are from the query.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from stratejaiz.ml.actions import ACTIONS
from stratejaiz.ml.features import FEATURE_NAMES
from stratejaiz.planner.engine import Engine
from stratejaiz.planner.evaluate import OptionValue, dr_values, linear_outcome_model
from stratejaiz.planner.legal import NOT_MOVES

K = 300
_T = FEATURE_NAMES.index("t")


@dataclass(frozen=True, slots=True)
class Option:
    """One ranked option: DR win probability after it, change vs now, interval, support.

    `ci90` is an interval of the absolute value (`now` + the interval of the change).
    `neighbour_distance` is the mean standardised distance from the query state to the units.
    """

    action: str
    value: float
    dwp: float
    ci90: tuple[float, float]
    n: int
    propensity: float
    neighbour_distance: float | None = None


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _option(v: OptionValue, now: float, distance: float | None) -> Option:
    """Shift the DR change onto the query state's win chance (kept inside [0, 1])."""
    value = float(np.clip(now + v.value, 0.0, 1.0))
    lo, hi = (float(np.clip(now + c, 0.0, 1.0)) for c in v.ci90)
    return Option(ACTIONS[v.action], value, value - now, (lo, hi), v.n, v.propensity, distance)


def root_options(engine: Engine, state: np.ndarray, our_team: str) -> list[Option]:
    """DR-ranked options at `state` for `our_team`, best first; guard failures left out."""
    rows, dist = engine.index.query(state, int(state[_T]), k=K)
    wp = engine.wp[rows]
    change, a = engine.wp_next[rows] - wp, engine.primary[rows]
    prop = engine.m7.predict(engine.x[rows], list(engine.team[rows]))
    score = _logit(wp)
    q = linear_outcome_model(score, change, a, len(ACTIONS))
    query_prop = engine.m7.predict(state.reshape(1, -1), [our_team])[0]
    now = float(engine.m1.predict(state.reshape(1, -1))[0])
    values = dr_values(change, a, prop, q, engine.series[rows], query_prop, score=score)
    distance = float(np.mean(dist)) if len(dist) else None
    out = [_option(v, now, distance) for v in values if ACTIONS[v.action] not in NOT_MOVES]
    return sorted(out, key=lambda o: o.value, reverse=True)
