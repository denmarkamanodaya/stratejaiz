"""Vision tables (D-115): where each team places control wards, by phase. Pure.

A control ward is used up when it is placed, so every `player-lost-item` "Control Ward" event
outside base is a ward placement with time, team, player and position. Positions are turned to
the warding team's view (its own base in the blue corner) so habits add up across sides.
Counts are plain sums over all games (like the other meta tables); team "*" is the league.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.model.zones import MAP_MAX, zone_expr
from stratejaiz.stats.inputs import MAP_DIAGONAL, Silver
from stratejaiz.stats.maps import hex_cell, hex_center, relative_zone

LEAGUE = "*"
PHASE_CUTS = (840, 1560)  # Laning 0-14, Mid 14-26, Late 26+ (the Game plan phases, D-110)


def plan_phase(clock: pl.Expr) -> pl.Expr:
    """Game plan phase key for a clock (seconds)."""
    return (
        pl.when(clock < PHASE_CUTS[0])
        .then(pl.lit("laning"))
        .when(clock < PHASE_CUTS[1])
        .then(pl.lit("mid"))
        .otherwise(pl.lit("late"))
    )


def placements(s: Silver) -> pl.DataFrame:
    """Every control ward with phase, role, side and team-relative position and zone."""
    g = s.games.filter(pl.col("patch").is_not_null())
    sides = pl.concat(
        [
            g.select(
                "game_id", pl.col("blue_team_id").alias("team_id"), pl.lit("blue").alias("side")
            ),
            g.select(
                "game_id", pl.col("red_team_id").alias("team_id"), pl.lit("red").alias("side")
            ),
        ]
    )
    roles = s.participants.select("game_id", "player_id", "role")
    w = s.wards.join(sides, on=["game_id", "team_id"]).join(
        roles, on=["game_id", "player_id"], how="left"
    )
    rx = pl.when(pl.col("side") == "blue").then(pl.col("x")).otherwise(MAP_MAX - pl.col("x"))
    ry = pl.when(pl.col("side") == "blue").then(pl.col("y")).otherwise(MAP_MAX - pl.col("y"))
    w = w.with_columns(rx=rx, ry=ry, phase=plan_phase(pl.col("clock_s")))
    q, r = hex_cell(pl.col("rx"), pl.col("ry"))
    return w.with_columns(
        q=q,
        r=r,
        zone_rel=relative_zone(zone_expr(pl.col("rx"), pl.col("ry")), pl.lit("blue")),
        deep=(pl.col("rx") + pl.col("ry")) > MAP_DIAGONAL / 2,
    )


def _with_league(frame: pl.DataFrame, keys: list[str], aggs: list[pl.Expr]) -> pl.DataFrame:
    team = frame.group_by(["team_id", *keys]).agg(aggs)
    league = frame.group_by(keys).agg(aggs).with_columns(team_id=pl.lit(LEAGUE))
    return pl.concat([team, league.select(team.columns)])


def team_games(s: Silver) -> pl.DataFrame:
    """Games per team (and the league: team-games), the denominator for wards per game."""
    g = s.games.filter(pl.col("patch").is_not_null())
    sides = pl.concat(
        [
            g.select(pl.col("blue_team_id").alias("team_id")),
            g.select(pl.col("red_team_id").alias("team_id")),
        ]
    )
    per = sides.group_by("team_id").len("games")
    return pl.concat(
        [per, pl.DataFrame({"team_id": [LEAGUE], "games": [sides.height]}, schema=per.schema)]
    )


def vision_tables(s: Silver) -> dict[str, pl.DataFrame]:
    """ward_hexes, ward_zones, ward_summary and ward_roles (all with the league as team "*")."""
    p = placements(s)
    hexes = _with_league(p, ["phase", "q", "r"], [pl.len().alias("wards")])
    cx, cy = hex_center(pl.col("q"), pl.col("r"))
    hexes = hexes.with_columns(x=cx.round(0), y=cy.round(0))
    zones = _with_league(
        p.filter(pl.col("zone_rel").is_not_null()), ["phase", "zone_rel"], [pl.len().alias("wards")]
    )
    summary = _with_league(
        p, ["phase"], [pl.len().alias("wards"), pl.col("deep").sum().alias("deep")]
    )
    games = team_games(s)
    summary = summary.join(games, on="team_id")
    first = p.group_by("team_id", "game_id").agg(pl.col("clock_s").min().alias("first_s"))
    first = pl.concat(
        [
            first.group_by("team_id").agg(
                pl.col("first_s").median().alias("first_s_p50"), pl.len().alias("first_n")
            ),
            first.select(
                pl.col("first_s").median().alias("first_s_p50"), pl.len().alias("first_n")
            ).with_columns(team_id=pl.lit(LEAGUE)),
        ],
        how="diagonal",
    )
    summary = summary.join(first, on="team_id", how="left")
    roles = _with_league(
        p.filter(pl.col("role").is_not_null()), ["role"], [pl.len().alias("wards")]
    ).join(games, on="team_id")
    return {"ward_hexes": hexes, "ward_zones": zones, "ward_summary": summary, "ward_roles": roles}
