"""Baron conversion and teamfights (D-117). Pure; team "*" is the league.

Baron: for each Baron kill, what the taking team gets in the 3-minute buff (towers, inhibitors,
kills, the gold swing, whether it ended the game) and what the other team loses.
Teamfights: kills chained within 15 s and 3,000 units of the previous kill; a chain of 3+ kills is
a fight, won by the side with more kills. After a won fight, the winner's first tower, dragon or
Baron within 60 s (else "reset"). An ace = five different players of one team die in a fight.
Death timers: seconds from a death to that player's next respawn. Plain sums over all games.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.model.zones import MAP_MAX
from stratejaiz.stats.inputs import Silver
from stratejaiz.stats.maps import hex_cell, hex_center
from stratejaiz.stats.vision import LEAGUE, plan_phase

BUFF_S = 180
CHAIN_S = 15
CHAIN_DIST = 3000.0
FIGHT_KILLS = 3
FOLLOW_S = 60
ACE = 5
FOLLOW_ORDER = ("tower", "dragon", "baron", "inhibitor")


def _sides(s: Silver) -> pl.DataFrame:
    g = s.games.filter(pl.col("patch").is_not_null())
    return pl.concat(
        [
            g.select(
                "game_id",
                pl.col("blue_team_id").alias("team_id"),
                pl.col("red_team_id").alias("opp_id"),
                pl.lit("blue").alias("side"),
            ),
            g.select(
                "game_id",
                pl.col("red_team_id").alias("team_id"),
                pl.col("blue_team_id").alias("opp_id"),
                pl.lit("red").alias("side"),
            ),
        ]
    )


def _league(frame: pl.DataFrame, keys: list[str], aggs: list[pl.Expr]) -> pl.DataFrame:
    team = frame.group_by(["team_id", *keys]).agg(aggs)
    league = frame.group_by(keys).agg(aggs).with_columns(team_id=pl.lit(LEAGUE))
    return pl.concat([team, league.select(team.columns)])


def _count_in(events: pl.DataFrame, windows: pl.DataFrame, who: str, name: str) -> pl.DataFrame:
    """Per window (game, team, start): events by the `who` team inside [start, start + BUFF_S]."""
    j = windows.join(events, left_on=["game_id", who], right_on=["game_id", "team_id"], how="left")
    hit = (pl.col("clock_s") >= pl.col("start")) & (pl.col("clock_s") <= pl.col("start") + BUFF_S)
    return j.group_by("game_id", "team_id", "start").agg(hit.fill_null(False).sum().alias(name))


def baron_windows(s: Silver) -> pl.DataFrame:
    """One row per Baron kill: taker, opponent, and what happened in the buff window."""
    sides = _sides(s)
    b = s.objectives.filter(pl.col("objective") == "baron").select(
        "game_id", "team_id", pl.col("clock_s").alias("start")
    )
    w = b.join(sides.select("game_id", "team_id", "opp_id"), on=["game_id", "team_id"])
    obj = s.objectives.select("game_id", "team_id", "clock_s", "objective")
    for name, kind in (("towers", "tower"), ("inhibitors", "inhibitor"), ("ended", "nexus")):
        ev = obj.filter(pl.col("objective") == kind).drop("objective")
        w = w.join(_count_in(ev, w, "team_id", name), on=["game_id", "team_id", "start"])
    kills = s.kills.select("game_id", pl.col("killer_team_id").alias("team_id"), "clock_s")
    w = w.join(_count_in(kills, w, "team_id", "kills"), on=["game_id", "team_id", "start"])
    w = w.join(
        _count_in(kills, w.select("game_id", "team_id", "start", "opp_id"), "opp_id", "kills_back"),
        on=["game_id", "team_id", "start"],
    )
    tf = s.team_frames.select("game_id", "team_id", "t", "gold")
    diff = tf.join(
        tf.rename({"team_id": "opp_id", "gold": "opp_gold"}), on=["game_id", "t"]
    ).filter(pl.col("team_id") != pl.col("opp_id"))
    diff = diff.select("game_id", "team_id", "t", (pl.col("gold") - pl.col("opp_gold")).alias("gd"))
    w = w.with_columns(t0=(pl.col("start") // 30 * 30), t1=((pl.col("start") + BUFF_S) // 30 * 30))
    w = w.join(diff.rename({"t": "t0", "gd": "gd0"}), on=["game_id", "team_id", "t0"], how="left")
    w = w.join(diff.rename({"t": "t1", "gd": "gd1"}), on=["game_id", "team_id", "t1"], how="left")
    return w.with_columns(swing=pl.col("gd1") - pl.col("gd0"), ended=pl.col("ended") > 0)


def baron_tables(s: Silver) -> dict[str, pl.DataFrame]:
    """baron_conversion (as taker and as the team that gave it up) and baron_first."""
    w = baron_windows(s)
    aggs = [
        pl.len().alias("barons"),
        pl.col("towers").sum(),
        pl.col("inhibitors").sum(),
        pl.col("kills").sum(),
        pl.col("kills_back").sum(),
        pl.col("ended").sum(),
        pl.col("swing").drop_nulls().sum().alias("swing_sum"),
        pl.col("swing").drop_nulls().len().alias("swing_n"),
    ]
    took = _league(w, [], aggs).with_columns(role=pl.lit("took"))
    gave = _league(w.with_columns(team_id=pl.col("opp_id")), [], aggs).with_columns(
        role=pl.lit("gave")
    )
    conv = pl.concat([took, gave])
    first = w.sort("start").unique("game_id", keep="first")
    sides = _sides(s)
    games_with = sides.join(
        first.select(
            "game_id", pl.col("team_id").alias("first_team"), pl.col("start").alias("first_s")
        ),
        on="game_id",
    )
    games_with = games_with.with_columns(took_first=pl.col("first_team") == pl.col("team_id"))
    fb = _league(
        games_with,
        [],
        [
            pl.len().alias("games"),
            pl.col("took_first").sum(),
            pl.col("first_s").filter(pl.col("took_first")).median().alias("first_s_p50"),
        ],
    )
    return {"baron_conversion": conv, "baron_first": fb}


def fights(s: Silver) -> pl.DataFrame:
    """One row per fight per team in it: kills, deaths, won, phase, end time, centroid, ace."""
    k = s.kills.filter(pl.col("x").is_not_null()).sort("game_id", "clock_s")
    gap = pl.col("clock_s") - pl.col("clock_s").shift(1).over("game_id")
    dist = (
        (pl.col("x") - pl.col("x").shift(1).over("game_id")) ** 2
        + (pl.col("y") - pl.col("y").shift(1).over("game_id")) ** 2
    ).sqrt()
    k = k.with_columns(new=(gap.is_null() | (gap > CHAIN_S) | (dist > CHAIN_DIST)).cast(pl.Int32))
    k = k.with_columns(fight=pl.col("new").cum_sum().over("game_id"))
    f = (
        k.group_by("game_id", "fight")
        .agg(
            pl.len().alias("size"),
            pl.col("clock_s").min().alias("start"),
            pl.col("clock_s").max().alias("end"),
            pl.col("x").mean(),
            pl.col("y").mean(),
        )
        .filter(pl.col("size") >= FIGHT_KILLS)
    )
    sides = _sides(s)
    per = f.join(sides, on="game_id")
    kills = k.join(f.select("game_id", "fight"), on=["game_id", "fight"])
    mine = kills.group_by("game_id", "fight", pl.col("killer_team_id").alias("team_id")).agg(
        pl.len().alias("kills"), pl.col("victim_id").n_unique().alias("victims")
    )
    per = per.join(mine, on=["game_id", "fight", "team_id"], how="left").with_columns(
        pl.col("kills", "victims").fill_null(0)
    )
    opp = mine.rename({"team_id": "opp_id", "kills": "deaths", "victims": "lost"})
    per = per.join(opp, on=["game_id", "fight", "opp_id"], how="left").with_columns(
        pl.col("deaths", "lost").fill_null(0)
    )
    rx = pl.when(pl.col("side") == "blue").then(pl.col("x")).otherwise(MAP_MAX - pl.col("x"))
    ry = pl.when(pl.col("side") == "blue").then(pl.col("y")).otherwise(MAP_MAX - pl.col("y"))
    return per.with_columns(
        won=pl.col("kills") > pl.col("deaths"),
        ace=pl.col("victims") >= ACE,
        phase=plan_phase(pl.col("start")),
        rx=rx,
        ry=ry,
    )


def _follow(per: pl.DataFrame, s: Silver) -> pl.DataFrame:
    """Each won fight: the winner's next tower, dragon, Baron or inhibitor (60 s), else reset."""
    won = per.filter(pl.col("won")).select("game_id", "fight", "team_id", "end", "ace")
    obj = s.objectives.filter(pl.col("objective").is_in(list(FOLLOW_ORDER))).select(
        "game_id", "team_id", "clock_s", "objective"
    )
    j = won.join(obj, on=["game_id", "team_id"], how="left").filter(
        pl.col("clock_s").is_null()
        | ((pl.col("clock_s") >= pl.col("end")) & (pl.col("clock_s") <= pl.col("end") + FOLLOW_S))
    )
    nxt = j.sort("clock_s", nulls_last=True).unique(["game_id", "fight", "team_id"], keep="first")
    return won.join(
        nxt.select("game_id", "fight", "team_id", "objective"),
        on=["game_id", "fight", "team_id"],
        how="left",
    ).with_columns(next=pl.col("objective").fill_null("reset"))


def fight_tables(s: Silver) -> dict[str, pl.DataFrame]:
    """fight_phases, fight_follow, fight_hexes and death_timers (league as team "*")."""
    per = fights(s)
    lost = pl.col("deaths") > pl.col("kills")
    phases = _league(
        per,
        ["phase"],
        [
            pl.len().alias("fights"),
            pl.col("won").sum().alias("wins"),
            lost.sum().alias("losses"),
            pl.col("game_id").n_unique().alias("games"),
        ],
    )
    fol = _follow(per, s)
    follow = _league(
        fol.with_columns(kind=pl.when(pl.col("ace")).then(pl.lit("ace")).otherwise(pl.lit("won"))),
        ["kind", "next"],
        [pl.len().alias("n")],
    )
    follow_all = _league(fol, ["next"], [pl.len().alias("n")]).with_columns(kind=pl.lit("any"))
    follow = pl.concat([follow, follow_all.select(follow.columns)])
    q, r = hex_cell(pl.col("rx"), pl.col("ry"))
    hexes = _league(
        per.with_columns(q=q, r=r),
        ["q", "r"],
        [pl.len().alias("fights"), pl.col("won").sum().alias("wins")],
    )
    cx, cy = hex_center(pl.col("q"), pl.col("r"))
    hexes = hexes.with_columns(x=cx.round(0), y=cy.round(0))
    deaths = s.kills.select(
        "game_id", pl.col("victim_id").alias("player_id"), pl.col("clock_s").alias("death_s")
    ).sort("death_s")
    resp = s.respawns.select("game_id", "player_id", pl.col("clock_s").alias("resp_s")).sort(
        "resp_s"
    )
    timers = deaths.join_asof(
        resp, left_on="death_s", right_on="resp_s", by=["game_id", "player_id"], strategy="forward"
    )
    teams = s.participants.select("game_id", "player_id", "team_id")
    timers = (
        timers.join(teams, on=["game_id", "player_id"])
        .with_columns(
            dead=pl.col("resp_s") - pl.col("death_s"), phase=plan_phase(pl.col("death_s"))
        )
        .filter(pl.col("dead").is_between(1, 150))
    )
    death = _league(
        timers, ["phase"], [pl.len().alias("deaths"), pl.col("dead").mean().alias("dead_mean")]
    )
    return {
        "fight_phases": phases,
        "fight_follow": follow,
        "fight_hexes": hexes,
        "death_timers": death,
    }
