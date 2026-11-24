"""Win paths (D-137, docs/design/story-upgrades-mock.html, upgrade 6). Pure over the context.

Three routes to a win, each a game state the planner already scores:

- early skirmish   ahead 2 kills and 500 gold at 6:00
- objective control two dragons and the Herald by 15:00
- scale and fight  even at 20:00

Per route: the win chance once it lands (M1 at that state), the planner's best line from there
(its moves, each with how many similar pro states back it), the win chance after that line
(`wp`, an upper view: it assumes each move lands), and the smallest n on the line. Routes rank by
the win chance once they land, the line value breaking ties; how often each route happens is not
part of the ranking (audit I14), and `best_basis` says so. Options, not orders (hard
rule 11): the web reads "if this route lands".
"""

from __future__ import annotations

from typing import Any

from stratejaiz.advise.context import Context
from stratejaiz.advise.planning import options_at

BEST_BASIS = (
    "Best = the highest win chance once the route lands; how often each route happens is not"
    " counted."
)

ROUTES: tuple[dict[str, Any], ...] = (
    {
        "key": "skirmish",
        "label": "Early skirmish",
        "t": 360,
        "overrides": {"kills_diff": 2, "gold_diff": 500},
    },
    {
        "key": "objectives",
        "label": "Objective control",
        "t": 900,
        "overrides": {"dragons_own": 2, "herald_diff": 1},
    },
    {"key": "scaling", "label": "Scale and fight", "t": 1200, "overrides": {}},
)


def win_paths(ctx: Context, our_team: str, their_team: str, side: str) -> dict[str, Any]:
    """The three routes with their win chance and the planner's line from each."""
    out = []
    for r in ROUTES:
        o = options_at(ctx, our_team, their_team, side, r["t"], r["overrides"])
        steps = o["line"]["steps"]
        out.append(
            {
                "key": r["key"],
                "label": r["label"],
                "t": r["t"],
                "overrides": r["overrides"],
                "wp_start": o["start_wp"],
                "wp": o["line"]["value"],
                "steps": [
                    {"t": s["t"], "action": s["action"], "dwp": s["dwp"], "n": s["n"]}
                    for s in steps
                ],
                "n": min((s["n"] for s in steps), default=0),
            }
        )
    # Best = highest win chance once the route lands; the line value (every planned move landing
    # too) only breaks ties, since it assumes success at each step.
    best = max(out, key=lambda p: (p["wp_start"], p["wp"]))["key"]
    return {"routes": out, "best": best, "best_basis": BEST_BASIS}
