"""Visible certainty (D-136, docs/design/story-upgrades-mock.html, upgrades 4 and A2-A6). Pure.

Rate cards (a share or win rate out of n games, fights or drakes) get:

- a 95% Wilson interval around the rate (`ci_low`, `ci_high`);
- a "certain gap": the distance from the baseline to the near edge of that interval, zero when the
  interval crosses the baseline. The card's score becomes certain gap / SHARE_SCALE, the same
  units as before, so small samples rank by what they can show, not by their point value (A3);
- a two-sided test of the rate against its baseline, and Benjamini-Hochberg across the rate cards
  of one page at a 10% false-discovery rate: `certainty` is "clear" or "maybe" (A5).

Per-game counts (control wards, deaths) get a Poisson interval the same way. Cards that are
neither (towers per Baron, per-minute player stats, usage scores) keep the effect x n/(n+K) score
and have no interval (`certainty` = None): we hold no per-game variance for them, so an interval
would be invented. Heroes "most played" cards are descriptive too (audit I3): the top share always
beats an even spread over the pool, so a test against it would only measure the selection.
Ranking puts "clear" first, then cards without an interval, then "maybe".

A card may carry `test_rate`: the raw rate its interval and test use when the shown value is
shrunk (comfort picks, audit M4); a 95% interval around an already-shrunk rate is no interval.

Heroes cards about one champion merge into the strongest one, with the others as `facts` (A6).
`eb_strength` fits the beta prior behind a league of rates by the method of moments (A2), used to
shrink scorecard rates before percentiles (A4).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

Z95 = 1.959964
FDR_Q = 0.10
SHARE_SCALE = 0.10  # same unit as insights.SHARE_SCALE: a 10-point gap = 1
RATE_KINDS = frozenset(
    {"dragon", "herald", "fights", "snowball", "comfort", "one_trick", "banned_vs"}
)
EB_MIN, EB_MAX = 2.0, 400.0


def wilson(p: float, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a rate `p` observed over `n` trials."""
    if n <= 0:
        return 0.0, 1.0
    d = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - half) / d), min(1.0, (centre + half) / d)


def certain_gap(lo: float, hi: float, baseline: float) -> float:
    """Distance from the baseline to the interval's near edge; 0 when the interval covers it."""
    if lo > baseline:
        return lo - baseline
    if hi < baseline:
        return baseline - hi
    return 0.0


def p_value(p: float, n: int, baseline: float) -> float:
    """Two-sided normal-approximation test of rate `p` over `n` trials against `baseline`."""
    if n <= 0 or baseline <= 0 or baseline >= 1:
        return 1.0
    z = abs(p - baseline) / math.sqrt(baseline * (1 - baseline) / n)
    return math.erfc(z / math.sqrt(2))


def bh_reject(pvals: Sequence[float], q: float = FDR_Q) -> list[bool]:
    """Benjamini-Hochberg: which hypotheses are rejected at false-discovery rate `q`."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    cutoff = -1
    for rank, i in enumerate(order, start=1):
        if pvals[i] <= q * rank / m:
            cutoff = rank
    keep = set(order[:cutoff]) if cutoff > 0 else set()
    return [i in keep for i in range(m)]


def poisson_interval(rate: float, n: int, z: float = Z95) -> tuple[float, float]:
    """Normal-approximation interval for a per-game count rate over `n` games."""
    if n <= 0:
        return 0.0, math.inf
    total = rate * n
    half = z * math.sqrt(max(total, 1.0))
    return max(0.0, (total - half) / n), (total + half) / n


def poisson_p(rate: float, n: int, baseline: float) -> float:
    """Two-sided test of a per-game count rate against a baseline rate."""
    if n <= 0 or baseline <= 0:
        return 1.0
    z = abs(rate - baseline) * n / math.sqrt(baseline * n)
    return math.erfc(z / math.sqrt(2))


def _is_count(c: dict[str, Any]) -> bool:
    return c["kind"] == "wards" or c.get("metric") == "deaths"


def certify(cards: list[dict[str, Any]], q: float = FDR_Q) -> list[dict[str, Any]]:
    """Intervals, certain-gap scores and clear/maybe labels on one page's rate and count cards.
    `raw_score` keeps the old effect x confidence score (the thesis reads it)."""
    for c in cards:
        c["raw_score"] = c["score"]
    tested, pvals = [], []
    for c in cards:
        n = int(c.get("trials") or c.get("n") or 0)  # trials: the denominator when it isn't n
        if not n:
            continue
        b = c["baseline"]
        if c["kind"] in RATE_KINDS and 0 <= c["value"] <= 1:
            rate = c.get("test_rate", c["value"])  # the raw rate when the value is shrunk (M4)
            lo, hi = wilson(rate, n)
            scale, p = SHARE_SCALE, p_value(rate, n, b)
        elif _is_count(c) and b > 0:
            lo, hi = poisson_interval(c["value"], n)
            scale, p = abs(b), poisson_p(c["value"], n, b)  # relative gap, as before
        else:
            continue
        gap = certain_gap(lo, hi, b)
        c.update(
            ci_low=round(lo, 4),
            ci_high=round(hi, 4),
            effect=round(gap / scale, 4),
            confidence=1.0,
            score=round(gap / scale, 4),
        )
        tested.append(c)
        pvals.append(p)
    for c, ok in zip(tested, bh_reject(pvals, q), strict=True):
        c["certainty"] = "clear" if ok and c["score"] > 0 else "maybe"
    return cards


def merge_by_champion(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One card per champion: the highest-scoring one, the others' headlines as its `facts`."""
    best: dict[str, dict[str, Any]] = {}
    rest: list[dict[str, Any]] = []
    for c in sorted(cards, key=lambda x: -x["score"]):
        champ = c.get("champion")
        if not champ or c["kind"] in {"one_trick", "pool_depth"}:  # role-level cards stay apart
            rest.append(c)
        elif champ in best:
            best[champ].setdefault("facts", []).append(c["headline"])
        else:
            best[champ] = {**c, "facts": []}
    return [*best.values(), *rest]


def eb_strength(wins: Sequence[float], games: Sequence[float]) -> float:
    """Beta-prior strength K (pseudo-games) for a league of rates, by the method of moments:
    between-team variance = observed variance - average binomial noise; K = m(1-m)/tau^2 - 1.
    Clamped to [EB_MIN, EB_MAX]; EB_MAX when the spread is all noise."""
    pairs = [(w, g) for w, g in zip(wins, games, strict=True) if g > 0]
    if len(pairs) < 3:
        return EB_MAX
    rates = [w / g for w, g in pairs]
    m = sum(rates) / len(rates)
    var = sum((r - m) ** 2 for r in rates) / (len(rates) - 1)
    noise = m * (1 - m) * sum(1 / g for _, g in pairs) / len(pairs)
    tau2 = var - noise
    if tau2 <= 0:
        return EB_MAX
    return max(EB_MIN, min(EB_MAX, m * (1 - m) / tau2 - 1))


def shrink(wins: float, games: float, mean: float, k: float) -> float:
    """A team's rate pulled toward the league mean by K pseudo-games."""
    return (wins + k * mean) / (games + k)
