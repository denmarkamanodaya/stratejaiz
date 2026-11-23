"""Summoner's Rift map geometry in game units (map bounds 0..15000 x -300..14700).

P1 needs only the fountain areas, to tag base positions (purchase events report the fountain).
The full zone set (lanes, river, jungle quadrants) is added in P2 (docs/02-architecture.md).

Fountain boxes were calibrated on 2026-11-23 from purchase positions in a 13-feed sample: blue
purchases cluster in x, y < 1,000 and red in x, y > 13,500 (LEARNING.md).
"""

from __future__ import annotations

BLUE_FOUNTAIN_MAX = 1300.0
RED_FOUNTAIN_MIN = 13400.0


def in_fountain(x: float | None, y: float | None) -> bool:
    """True when the position is inside either team's fountain area."""
    if x is None or y is None:
        return False
    blue = x <= BLUE_FOUNTAIN_MAX and y <= BLUE_FOUNTAIN_MAX
    red = x >= RED_FOUNTAIN_MIN and y >= RED_FOUNTAIN_MIN
    return blue or red
