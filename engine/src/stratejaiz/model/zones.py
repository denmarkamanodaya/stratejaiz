"""Summoner's Rift zones in game units (map bounds 0..15000 x -300..14700). Defined once (P2).

Blue base is bottom-left, red base top-right. Zones, in priority order:
fountain (inside base) -> base -> top/bot lane (map edges) -> mid lane (main diagonal) ->
top/bot river (anti-diagonal band) -> four jungle quadrants (blue/red x top/bot).

Calibration (2026-11-23, all 745 feeds; LEARNING.md):
- fountain: purchase positions cluster in x, y < 1,000 (blue) and > 13,500 (red);
- lanes: median player position at each turret kill. Outer and inner turrets sit at x ~ 1,300
  (top, left edge), y ~ 13,500 (top, top edge), y ~ 1,350 / x ~ 13,500 (bot) and on x = y (mid);
- bases: inhibitor turrets (tier 3) sit near 4,400 (blue) and 10,300-11,100 (red).

`zone_expr` is the vectorised source of truth; `zone_of` evaluates the same rules for one point.
"""

from __future__ import annotations

import polars as pl

BLUE_FOUNTAIN_MAX = 1300.0
RED_FOUNTAIN_MIN = 13400.0
BLUE_BASE_MAX = 4200.0
RED_BASE_MIN = 10600.0
EDGE_LANE_WIDTH = 2600.0  # top lane: x < 2600 or y > MAP_MAX - 2600; bot mirrored
MAP_MAX = 14800.0
MID_HALF_WIDTH = 1500.0  # |y - x| < 1500
RIVER_HALF_WIDTH = 1000.0  # |x + y - MAP_MAX| < 1000

ZONES = (
    "fountain",
    "base_blue",
    "base_red",
    "top_lane",
    "bot_lane",
    "mid_lane",
    "top_river",
    "bot_river",
    "jungle_blue_top",
    "jungle_blue_bot",
    "jungle_red_top",
    "jungle_red_bot",
)
LANE_OF_ZONE = {"top_lane": "top", "mid_lane": "mid", "bot_lane": "bot"}


def zone_expr(x: pl.Expr, y: pl.Expr) -> pl.Expr:
    """Polars expression giving the zone name for each (x, y); null when a coordinate is null."""
    blue_fountain = (x <= BLUE_FOUNTAIN_MAX) & (y <= BLUE_FOUNTAIN_MAX)
    red_fountain = (x >= RED_FOUNTAIN_MIN) & (y >= RED_FOUNTAIN_MIN)
    top_side = y > x
    blue_side = (x + y) < MAP_MAX
    edge = MAP_MAX - EDGE_LANE_WIDTH
    return (
        pl.when(x.is_null() | y.is_null())
        .then(None)
        .when(blue_fountain | red_fountain)
        .then(pl.lit("fountain"))
        .when((x < BLUE_BASE_MAX) & (y < BLUE_BASE_MAX))
        .then(pl.lit("base_blue"))
        .when((x > RED_BASE_MIN) & (y > RED_BASE_MIN))
        .then(pl.lit("base_red"))
        .when((x < EDGE_LANE_WIDTH) | (y > edge))
        .then(pl.lit("top_lane"))
        .when((y < EDGE_LANE_WIDTH) | (x > edge))
        .then(pl.lit("bot_lane"))
        .when((y - x).abs() < MID_HALF_WIDTH)
        .then(pl.lit("mid_lane"))
        .when((x + y - MAP_MAX).abs() < RIVER_HALF_WIDTH)
        .then(pl.when(top_side).then(pl.lit("top_river")).otherwise(pl.lit("bot_river")))
        .when(blue_side & top_side)
        .then(pl.lit("jungle_blue_top"))
        .when(blue_side)
        .then(pl.lit("jungle_blue_bot"))
        .when(top_side)
        .then(pl.lit("jungle_red_top"))
        .otherwise(pl.lit("jungle_red_bot"))
    )


def zone_of(x: float | None, y: float | None) -> str | None:
    """Zone name of one point, using the same rules as `zone_expr`."""
    frame = pl.DataFrame({"x": [x], "y": [y]}, schema={"x": pl.Float64, "y": pl.Float64})
    return frame.select(zone_expr(pl.col("x"), pl.col("y"))).item()


def in_fountain(x: float | None, y: float | None) -> bool:
    """True when the position is inside either team's fountain area (used by bronze ingest)."""
    if x is None or y is None:
        return False
    blue = x <= BLUE_FOUNTAIN_MAX and y <= BLUE_FOUNTAIN_MAX
    red = x >= RED_FOUNTAIN_MIN and y >= RED_FOUNTAIN_MIN
    return blue or red


# Schematic geometry for the web map (the approved mock): drawn in game units, blue base at
# (0, 0). Lanes run blue base -> red base; quadrants are the four jungle areas. Exported through
# /v1/meta so the SVG and the engine share one source.
MAP_GEOMETRY: dict[str, object] = {
    "size": 15000,
    "lanes": {
        "top": [[1100, 2400], [1100, 13900], [12600, 13900]],
        "mid": [[2400, 2400], [12600, 12600]],
        "bot": [[2400, 1100], [13900, 1100], [13900, 12600]],
    },
    "quadrants": {
        "jungle_blue_top": [[1100, 2400], [1100, 13900], [7500, 7500], [2400, 2400]],
        "jungle_blue_bot": [[2400, 1100], [13900, 1100], [7500, 7500], [2400, 2400]],
        "jungle_red_top": [[1100, 13900], [12600, 13900], [12600, 12600], [7500, 7500]],
        "jungle_red_bot": [[13900, 1100], [13900, 12600], [12600, 12600], [7500, 7500]],
    },
    "river": [[1500, 13500], [13500, 1500]],
    "bases": {"blue": [1300, 1300], "red": [13700, 13700]},
    "pits": {"baron": [5000, 10400], "dragon": [9900, 4500]},
    "diagonal": MAP_MAX * 2,  # lane depth = (x + y) / diagonal, from the blue corner
}
