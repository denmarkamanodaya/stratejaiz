"""Legal macro actions for a state (P6 task 3). Pure.

Objectives only inside their observed windows (an action covers the next 3 minutes, so it is
legal when the window opens before t + 3 min). Towers only while some are standing; reset/farm
is always legal.

"Skirmish won" is not a move (D-83): it is defined by its outcome (+2 kills), so similar states
that "chose" it gained by construction and the planner would recommend it every time. It stays
in the M4 tables as context. Objective moves carry a milder version of the same bias (only
successful takes are labelled); the output says "pros who took X", never "do X".
"""

from __future__ import annotations

import numpy as np

from stratejaiz.ml.actions import ACTIONS, HORIZON_S
from stratejaiz.ml.features import FEATURE_NAMES

TOWERS_PER_SIDE = 11  # 3 lanes x 3 tiers + 2 nexus turrets
NOT_MOVES = frozenset({"skirmish"})
_T = FEATURE_NAMES.index("t")


def legal_actions(
    state: np.ndarray, windows: dict[str, tuple[int, int | None]], towers_taken: int | None = None
) -> list[int]:
    """Indices into ACTIONS that are legal at this state.

    `towers_taken`: towers we have destroyed so far, when the caller knows it (the state holds
    only the difference); towers stay legal below 11.
    """
    t = float(state[_T])
    out = []
    for i, action in enumerate(ACTIONS):
        if action in NOT_MOVES:
            continue
        if action in windows:
            lo, hi = windows[action]
            if t + HORIZON_S < lo or (hi is not None and t > hi):
                continue
        if (
            action.startswith("tower_")
            and towers_taken is not None
            and towers_taken >= TOWERS_PER_SIDE
        ):
            continue
        out.append(i)
    return out
