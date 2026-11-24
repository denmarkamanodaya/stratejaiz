"""Draft win chance from the start and the counted lanes (audit 2026-11-24, H1 and M8). Pure.

A lane's win chance already holds the side: the M2 intercept carries it (`ml/matchup.py`) and the
lane prior adds it (`lane_estimate.prior_of`). The start holds it too (M1 at 0:00 plus both
teams' side records, D-144). So each lane is measured against the side's neutral lane, and the
side counts once:

    p_even(blue) = sigmoid(M2 intercept)            p_even(red) = 1 - p_even(blue)
    p_fair       = sigmoid(logit(p_lane) - logit(p_even(side)))     side-neutral lane value
    win          = sigmoid(logit(start) + (1/5) * sum over counted lanes of logit(p_fair))

A lane without a basis adds 0. Each counted lane moves the chance on its own, so a favoured pick
(p_fair > 0.5) can never lower it. Lane thresholds (cover, push / survive, favoured / behind) read
p_fair; p_lane stays the lane win chance shown.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from stratejaiz.advise.context import memo

LANES = 5  # a draft has five lanes; each counted lane adds a fifth of its log-odds edge
EPS = 1e-6


def logit(p: float) -> float:
    """Log-odds of a probability, clamped away from 0 and 1."""
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    """Probability from log-odds."""
    return 1 / (1 + math.exp(-x))


def p_even(ctx: Any, side: str) -> float:
    """The side's neutral lane: M2's win chance for a mirror lane (same champion both sides)."""

    def build() -> float:
        blue = sigmoid(float(ctx.m2.win.intercept_[0]))
        return blue if side == "blue" else 1 - blue

    return memo(ctx, f"p_even:{side}", build)


def fair(p_lane: float, even: float) -> float:
    """The side-neutral lane value: 0.5 for a lane as good as the side's neutral lane."""
    return sigmoid(logit(p_lane) - logit(even))


def combine(start: float, p_lanes: Sequence[float], even: float) -> float:
    """Win chance from the start and the counted lanes' win chances (see the module doc)."""
    return sigmoid(logit(start) + sum(logit(fair(p, even)) for p in p_lanes) / LANES)


def draft_chance(ctx: Any, side: str, start: float, p_lanes: Sequence[float]) -> dict[str, float]:
    """`win`, `lane_edge` (= win - start) and `p_even` for one draft (counted lanes only)."""
    even = p_even(ctx, side)
    win = combine(start, p_lanes, even)
    return {"win": round(win, 4), "lane_edge": round(win - start, 4), "p_even": round(even, 4)}
