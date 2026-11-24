"""Expectimax planner over the opponent's habitual replies (P6 task 4, docs/04-chess-engine.md).

Each step is 3 minutes. For every frontier state: find similar pro states (M3), take the
opponent's top-3 replies from M7 (seen from their side, renormalised), and for each legal action
average M1 over the M6 next states. Keep the best `beam` lines; prune moves with n < 15. The
result is ranked options with values, n and fallback flags, never a single order (D-33).

Each M6 next state is the frontier state plus the neighbours' mean 3-minute change (H8). A step's
value is the reply-weighted mean of M1 at each reply's mean next state: M1 of a mean state, not
the mean of M1 over the neighbours' own next states (I12). Flags such as "Baron buff up" can be
fractions in a mean state, and M1 is not linear in them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from stratejaiz.ml.actions import ACTIONS, HORIZON_S
from stratejaiz.ml.features import FEATURE_NAMES, mirror
from stratejaiz.planner.engine import Engine
from stratejaiz.planner.legal import legal_actions
from stratejaiz.planner.transition import neighbour_view, sample_mean

DEPTH = 3
BEAM = 4
REPLIES = 3
K = 300
_T = FEATURE_NAMES.index("t")


@dataclass
class Step:
    """One move in a line: our action, their likely replies and the support behind it."""

    t: int
    action: str
    value: float  # expected M1 over their replies, each at its mean next state (P(win))
    dwp: float  # value minus M1 at the step's start
    n_min: int  # smallest support over the replies used
    replies: list[dict] = field(default_factory=list)  # {reply, p, n, fallback}


@dataclass
class Line:
    """A sequence of steps with its final value."""

    state: np.ndarray
    steps: list[Step]
    value: float


@dataclass
class Plan:
    """Principal line, the ranked alternatives at the root, branches per reply, pruned moves."""

    start_wp: float
    principal: Line
    alternatives: list[Line]
    branches: dict[str, Line]
    pruned: list[dict]


def reply_distribution(
    engine: Engine, state: np.ndarray, their_team: str, uniform: bool = False
) -> list[tuple[int, float]]:
    """Their top replies with renormalised probabilities (M7 from their side).

    `uniform` drops M7: every action is an equally likely reply (the "no scouting" baseline).
    """
    if uniform:
        return [(i, 1.0 / len(ACTIONS)) for i in range(len(ACTIONS))]
    p = engine.m7.predict(mirror(state).reshape(1, -1), [their_team])[0]
    top = np.argsort(p)[::-1][:REPLIES]
    total = p[top].sum()
    return [(int(i), float(p[i] / total)) for i in top]


def _expand(
    engine: Engine,
    line: Line,
    their_team: str,
    uniform: bool,
    pruned: list[dict],
    start_wp: float,
) -> list[tuple[Line, list[np.ndarray]]]:
    """Every legal move from `line` with its reply states; `start_wp` = M1 at `line.state`."""
    state = line.state
    t = int(state[_T])
    rows, _ = engine.index.query(state, t, k=K)
    view = neighbour_view(engine, rows)
    replies = reply_distribution(engine, state, their_team, uniform)
    out = []
    history = [s.action for s in line.steps]
    for a in legal_actions(state, engine.windows, history=history):
        nexts, probs, info = [], [], []
        for r, p in replies:
            tr = sample_mean(engine, view, a, r, state)
            info.append({"reply": ACTIONS[r], "p": round(p, 3), "n": tr.n, "fallback": tr.fallback})
            if tr.state is None:
                nexts = []
                break
            nexts.append(tr.state)
            probs.append(p)
        if not nexts:
            pruned.append({"t": t, "action": ACTIONS[a], "reason": "n < 15", "detail": info})
            continue
        step = Step(t, ACTIONS[a], 0.0, 0.0, min(i["n"] for i in info), info)
        out.append((Line(state, [*line.steps, step], start_wp), [*nexts, np.array(probs)]))
    return out


def _score(engine: Engine, expansions: list[tuple[Line, list[np.ndarray]]]) -> list[Line]:
    """Evaluate every expansion's reply states with one batched M1 call."""
    if not expansions:
        return []
    states = np.vstack([s for _, parts in expansions for s in parts[:-1]])
    wps = engine.m1.predict(states)
    lines, cursor = [], 0
    for line, parts in expansions:
        probs = parts[-1]
        k = len(probs)
        value = float(np.dot(probs, wps[cursor : cursor + k]))
        expected = np.average(np.vstack(parts[:-1]), axis=0, weights=probs)
        cursor += k
        step = line.steps[-1]
        step.value, step.dwp = value, value - line.value
        lines.append(Line(expected, line.steps, value))
    return lines


def plan(
    engine: Engine,
    state: np.ndarray,
    their_team: str,
    depth: int = DEPTH,
    beam: int = BEAM,
    uniform_replies: bool = False,
    with_branches: bool = True,
) -> Plan:
    """Beam expectimax from `state` (our view). Lines are ranked by expected win probability."""
    start_wp = float(engine.m1.predict(state.reshape(1, -1))[0])
    pruned: list[dict] = []
    frontier = [Line(state.astype(float), [], start_wp)]
    root: list[Line] = []
    for d in range(depth):
        # One batched M1 call for the frontier's start values and one for all their expansions
        # (the same numbers as per-line calls, far fewer model invocations).
        starts = engine.m1.predict(np.vstack([ln.state for ln in frontier]))
        expansions = []
        for line, wp in zip(frontier, starts, strict=True):
            expansions += _expand(engine, line, their_team, uniform_replies, pruned, float(wp))
        candidates = _score(engine, expansions)
        if not candidates:
            break
        candidates.sort(key=lambda ln: ln.value, reverse=True)
        if d == 0:
            root = list(candidates)
        frontier = [_advance(c) for c in candidates[:beam]]
    if frontier and frontier[0].steps:
        best = max(frontier, key=lambda ln: ln.value)
    else:
        best = Line(state, [], start_wp)
    branches = {}
    if with_branches and best.steps:
        branches = _branches(engine, state, best, their_team, uniform_replies)
    return Plan(start_wp, best, root[1 : beam + 1], branches, pruned)


def _advance(line: Line) -> Line:
    nxt = line.state.copy()
    nxt[_T] = line.steps[-1].t + HORIZON_S
    return Line(nxt, line.steps, line.value)


def _branches(
    engine: Engine, state: np.ndarray, best: Line, their_team: str, uniform: bool
) -> dict[str, Line]:
    """If they reply differently to our first move: the best continuation for each likely reply."""
    first = best.steps[0]
    rows, _ = engine.index.query(state, int(state[_T]), k=K)
    view = neighbour_view(engine, rows)
    a = ACTIONS.index(first.action)
    out = {}
    for reply in first.replies:
        tr = sample_mean(engine, view, a, ACTIONS.index(reply["reply"]), state)
        if tr.state is None:
            continue
        nxt = tr.state.copy()
        nxt[_T] = first.t + HORIZON_S
        sub = plan(
            engine,
            nxt,
            their_team,
            depth=max(len(best.steps) - 1, 1),
            uniform_replies=uniform,
            with_branches=False,
        )
        out[reply["reply"]] = Line(nxt, [first, *sub.principal.steps], sub.principal.value)
    return out


def reply_outcomes(engine: Engine, state: np.ndarray, their_team: str) -> dict[str, list[dict]]:
    """For every supported move from `state`: their likely replies (p, n) and our win chance
    after each (M1 at the reply's next state). One batched M1 call (D-140)."""
    start = float(engine.m1.predict(state.reshape(1, -1))[0])
    exps = _expand(engine, Line(state.astype(float), [], start), their_team, False, [], start)
    if not exps:
        return {}
    wps = engine.m1.predict(np.vstack([s for _, parts in exps for s in parts[:-1]]))
    out, cursor = {}, 0
    for line, parts in exps:
        step = line.steps[-1]
        k = len(parts) - 1
        out[step.action] = [
            {**info, "wp": round(float(wp), 4)}
            for info, wp in zip(step.replies, wps[cursor : cursor + k], strict=True)
        ]
        cursor += k
    return out
