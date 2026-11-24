"""Dragon soul by element and Herald drops (D-116). Pure; team "*" is the league.

Drakes: every dragon kill carries its element (`objectives.subtype`). The rift takes the element
of the third drake, so the soul element of a game is the third drake's element, and the soul goes
to the first team with four drakes. Herald: an "Eye of the Herald" leaving a player's inventory
outside base is the Herald being released; its position gives the lane. Positions are turned to
the releasing team's view (own base in the blue corner) with `maps.mirror_to_blue`, which keeps
lanes, so the drop lane is the physical lane and conversion compares it with the physical lane of
the plate or tower that fell. Plain sums over all games.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.model.zones import zone_expr
from stratejaiz.stats.inputs import Silver
from stratejaiz.stats.maps import blue_view, hex_cell, hex_center
from stratejaiz.stats.vision import LEAGUE

SOUL_DRAKES = 4
SOUL_ELEMENT_DRAKE = 3
FOLLOW_S = 90  # a drop "converts" when that lane's plate or tower falls within 90 s
DROP_LANE = {
    "top_lane": "top",
    "mid_lane": "mid",
    "bot_lane": "bot",
    "top_river": "river",
    "bot_river": "river",
}


def _sides(s: Silver) -> pl.DataFrame:
    g = s.games.filter(pl.col("patch").is_not_null())
    return pl.concat(
        [
            g.select(
                "game_id",
                pl.col("blue_team_id").alias("team_id"),
                pl.lit("blue").alias("side"),
                (pl.col("winner_team_id") == pl.col("blue_team_id")).alias("won"),
            ),
            g.select(
                "game_id",
                pl.col("red_team_id").alias("team_id"),
                pl.lit("red").alias("side"),
                (pl.col("winner_team_id") == pl.col("red_team_id")).alias("won"),
            ),
        ]
    )


def _drakes(s: Silver) -> pl.DataFrame:
    keep = _sides(s).select("game_id").unique()
    d = s.objectives.filter(pl.col("objective") == "dragon", pl.col("subtype").is_not_null()).join(
        keep, on="game_id"
    )
    d = d.sort("game_id", "clock_s").with_columns(
        k=pl.int_range(1, pl.len() + 1).over("game_id"),
        team_k=pl.int_range(1, pl.len() + 1).over("game_id", "team_id"),
    )
    return d.select(
        "game_id", "clock_s", "team_id", pl.col("subtype").alias("element"), "k", "team_k"
    )


def soul_games(s: Silver) -> pl.DataFrame:
    """One row per game with a soul: soul element, soul team, soul time, whether it won."""
    d = _drakes(s)
    element = d.filter(pl.col("k") == SOUL_ELEMENT_DRAKE).select("game_id", "element")
    soul = d.filter(pl.col("team_k") == SOUL_DRAKES).sort("clock_s").unique("game_id", keep="first")
    soul = soul.select("game_id", "team_id", pl.col("clock_s").alias("soul_s")).join(
        element, on="game_id"
    )
    return soul.join(_sides(s).select("game_id", "team_id", "won"), on=["game_id", "team_id"])


def _league(frame: pl.DataFrame, keys: list[str], aggs: list[pl.Expr]) -> pl.DataFrame:
    team = frame.group_by(["team_id", *keys]).agg(aggs)
    league = frame.group_by(keys).agg(aggs).with_columns(team_id=pl.lit(LEAGUE))
    return pl.concat([team, league.select(team.columns)])


def drake_tables(s: Silver) -> dict[str, pl.DataFrame]:
    """drake_elements (share of each element's drakes a team takes in its games, soul record)
    and drake_summary (first drake, soul rate and time, Elder)."""
    sides = _sides(s)
    d = _drakes(s)
    # Each team's games x every drake in those games: taken when the drake's team is the team.
    seen = sides.select("game_id", "team_id").join(
        d.select("game_id", "element", pl.col("team_id").alias("taker")), on="game_id"
    )
    seen = seen.with_columns(taken=pl.col("taker") == pl.col("team_id"))
    elements = seen.group_by("team_id", "element").agg(
        pl.len().alias("drakes"), pl.col("taken").sum()
    )
    league_el = (
        d.group_by("element")
        .agg(pl.len().alias("drakes"))
        .with_columns(taken=(pl.col("drakes") / 2).round(0).cast(pl.UInt32), team_id=pl.lit(LEAGUE))
    )
    elements = pl.concat([elements, league_el.select(elements.columns)], how="vertical_relaxed")
    soul = soul_games(s)
    soul_rec = _league(
        soul, ["element"], [pl.len().alias("soul_games"), pl.col("won").sum().alias("soul_wins")]
    )
    elements = elements.join(soul_rec, on=["team_id", "element"], how="left").fill_null(0)
    first = d.filter(pl.col("k") == 1).select("game_id", pl.col("team_id").alias("first_team"))
    per = sides.join(first, on="game_id", how="left").with_columns(
        first_taken=pl.col("first_team") == pl.col("team_id")
    )
    elder = (
        s.objectives.filter(pl.col("objective") == "elder")
        .group_by("game_id")
        .agg(pl.col("team_id").alias("elder_teams"))
    )
    per = per.join(elder, on="game_id", how="left").with_columns(
        elder_game=pl.col("elder_teams").is_not_null(),
        elder_taken=pl.col("elder_teams").list.contains(pl.col("team_id")).fill_null(False),
    )
    summary = _league(
        per,
        [],
        [
            pl.len().alias("games"),
            pl.col("first_taken").sum().alias("first_taken"),
            pl.col("elder_game").sum().alias("elder_games"),
            pl.col("elder_taken").sum().alias("elder_taken"),
        ],
    )
    souls = _league(
        soul, [], [pl.len().alias("soul_games"), pl.col("soul_s").median().alias("soul_s_p50")]
    )
    summary = summary.join(souls, on="team_id", how="left").with_columns(
        pl.col("soul_games").fill_null(0)
    )
    return {"drake_elements": elements, "drake_summary": summary}


def herald_tables(s: Silver) -> dict[str, pl.DataFrame]:
    """herald_drops (lane, drops, time, delay after the take, conversion) and herald_hexes."""
    sides = _sides(s)
    u = s.heralds.join(sides.select("game_id", "team_id", "side"), on=["game_id", "team_id"])
    rx, ry = blue_view(pl.col("x"), pl.col("y"), pl.col("side") == "red")
    u = u.with_columns(rx=rx, ry=ry).with_columns(
        lane=zone_expr(pl.col("rx"), pl.col("ry")).replace_strict(DROP_LANE, default="other")
    )
    take = s.objectives.filter(pl.col("objective") == "herald").select(
        "game_id", "team_id", pl.col("clock_s").alias("take_s")
    )
    u = u.join(
        take.sort("take_s").unique(["game_id", "team_id"], keep="last"),
        on=["game_id", "team_id"],
        how="left",
    )
    u = u.with_columns(
        delay=pl.when(pl.col("take_s") <= pl.col("clock_s")).then(
            pl.col("clock_s") - pl.col("take_s")
        )
    )
    falls = s.objectives.filter(pl.col("objective").is_in(["plate", "tower"])).select(
        "game_id", "team_id", pl.col("lane").alias("lane_hit"), pl.col("clock_s").alias("hit_s")
    )
    conv = (
        u.join(falls, on=["game_id", "team_id"], how="left")
        .with_columns(
            hit=(pl.col("lane_hit") == pl.col("lane"))
            & (pl.col("hit_s") >= pl.col("clock_s"))
            & (pl.col("hit_s") <= pl.col("clock_s") + FOLLOW_S)
        )
        .group_by("game_id", "team_id", "clock_s")
        .agg(pl.col("hit").any().fill_null(False).alias("converted"))
    )
    u = u.join(conv, on=["game_id", "team_id", "clock_s"], how="left")
    drops = _league(
        u,
        ["lane"],
        [
            pl.len().alias("drops"),
            pl.col("clock_s").median().alias("t_p50"),
            pl.col("delay").median().alias("delay_p50"),
            pl.col("converted").sum().alias("converted"),
        ],
    )
    q, r = hex_cell(pl.col("rx"), pl.col("ry"))
    hexes = _league(u.with_columns(q=q, r=r), ["q", "r"], [pl.len().alias("drops")])
    cx, cy = hex_center(pl.col("q"), pl.col("r"))
    hexes = hexes.with_columns(x=cx.round(0), y=cy.round(0))
    return {"herald_drops": drops, "herald_hexes": hexes}
