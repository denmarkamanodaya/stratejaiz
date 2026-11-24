"""Objective tables: objective_windows, ult_usage (P4). Pure."""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import hist_quantiles, low_data, to_bin, weighted
from stratejaiz.stats.inputs import Silver, players

CLOCK_BIN = 30
FIRST_OBJECTIVES = ("dragon", "void_grub", "herald", "tower", "baron")
FIGHT_WINDOW_S = 15
EPICS = ("dragon", "elder", "void_grub", "herald", "baron", "atakhan")


def _firsts(s: Silver) -> pl.DataFrame:
    g = s.games.filter(pl.col("patch").is_not_null()).select("game_id", "patch")
    return (
        s.objectives.filter(
            pl.col("objective").is_in(FIRST_OBJECTIVES), pl.col("team_id").is_not_null()
        )
        .sort("clock_s")
        .group_by("game_id", "objective")
        .first()
        .join(g, on="game_id")
    )


def objective_windows_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """First-objective clock histograms (global and by the team that took it) and team counts."""
    f = _firsts(s).with_columns(bin=to_bin(pl.col("clock_s"), CLOCK_BIN))
    g = s.games.filter(pl.col("patch").is_not_null())
    team_games = (
        pl.concat(
            [
                g.select("patch", pl.col("blue_team_id").alias("team_id")),
                g.select("patch", pl.col("red_team_id").alias("team_id")),
            ]
        )
        .group_by("patch", "team_id")
        .len("n")
    )
    return {
        "objective_first_hist": f.group_by("patch", "objective", "bin").len("n"),
        "objective_first_team_hist": f.group_by("patch", "team_id", "objective", "bin").len("n"),
        "team_games": team_games,
    }


def objective_windows_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, team_weights: pl.DataFrame
) -> pl.DataFrame:
    """Clock p25/p50/p75, earliest and latest first-kill clock of each objective; per team: the
    first-take rate.

    Rows with `team_id = '*'` are global (all games, `games` null). Team rows carry the team's
    raw `games`, the denominator of `first_rate`, and their low-data flag is on those games;
    `n` stays the number of first takes behind the clock quantiles.
    """
    glob = weighted(suff["objective_first_hist"], weights, ["objective", "bin"])
    gq = (
        hist_quantiles(glob, ["objective"], CLOCK_BIN)
        .join(
            glob.group_by("objective").agg(
                (pl.col("bin").min() * CLOCK_BIN).alias("earliest_s"),
                ((pl.col("bin").max() + 1) * CLOCK_BIN).alias("latest_s"),
            ),
            on="objective",
        )
        .with_columns(
            team_id=pl.lit("*"),
            first_rate=pl.lit(None, dtype=pl.Float64),
            games=pl.lit(None, dtype=pl.Int64),
        )
    )
    team = weighted(
        suff["objective_first_team_hist"], team_weights, ["team_id", "objective", "bin"]
    )
    tq = hist_quantiles(team, ["team_id", "objective"], CLOCK_BIN).join(
        team.group_by("team_id", "objective").agg(
            (pl.col("bin").min() * CLOCK_BIN).alias("earliest_s"),
            ((pl.col("bin").max() + 1) * CLOCK_BIN).alias("latest_s"),
        ),
        on=["team_id", "objective"],
    )
    games = weighted(suff["team_games"], team_weights, ["team_id"]).select(
        "team_id", pl.col("n").cast(pl.Int64).alias("games"), pl.col("n_eff").alias("games_eff")
    )
    tq = (
        tq.join(games, on="team_id")
        .with_columns(first_rate=pl.col("n_eff") / pl.col("games_eff"))
        .drop("games_eff")
    )
    cols = ["team_id", "objective", "n", "n_eff", "p25", "p50", "p75", "earliest_s", "latest_s"]
    cols += ["first_rate", "games"]
    out = pl.concat([gq.select(cols), tq.select(cols)])
    base = pl.coalesce("games", "n")  # team rows: team games; global rows: games with a take
    return out.with_columns(low_data=low_data(base)).sort("team_id", "objective")


def ult_usage_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """R casts per champion: games, casts, casts within 15 s of a fight, first-R histogram."""
    p = players(s).select("game_id", "player_id", "team_id", "patch", "champion")
    casts = s.abilities.filter(pl.col("ability") == "r").join(p, on=["game_id", "player_id"])
    fights = pl.concat(
        [
            s.kills.select("game_id", "clock_s", pl.col("killer_id").alias("player_id")),
            s.kills.select("game_id", "clock_s", pl.col("victim_id").alias("player_id")),
            s.kills.select("game_id", "clock_s", pl.col("assists").alias("player_id")).explode(
                "player_id"
            ),
        ]
    ).rename({"clock_s": "fight_s"})
    epics = (
        s.objectives.filter(pl.col("objective").is_in(EPICS))
        .join(p.select("game_id", "team_id", "player_id"), on=["game_id", "team_id"])
        .select("game_id", "player_id", pl.col("clock_s").alias("fight_s"))
    )
    events = pl.concat([fights, epics], how="diagonal").sort("fight_s")
    near = (
        casts.sort("clock_s")
        .join_asof(
            events,
            left_on="clock_s",
            right_on="fight_s",
            by=["game_id", "player_id"],
            strategy="nearest",
            tolerance=FIGHT_WINDOW_S,
            check_sortedness=False,
        )
        .with_columns(near_fight=pl.col("fight_s").is_not_null())
    )
    per_game = near.group_by("game_id", "player_id", "patch", "champion").agg(
        pl.len().alias("casts"),
        pl.col("near_fight").sum().alias("casts_near_fight"),
        pl.col("clock_s").min().alias("first_r_s"),
    )
    games = p.group_by("patch", "champion").len("games")
    return {
        "ult_casts": per_game.group_by("patch", "champion")
        .agg(pl.col("casts").sum(), pl.col("casts_near_fight").sum())
        .join(games, on=["patch", "champion"], how="right"),
        "ult_first_hist": per_game.group_by(
            "patch", "champion", to_bin(pl.col("first_r_s"), CLOCK_BIN).alias("bin")
        ).len("n"),
    }


def ult_usage_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, champions: pl.DataFrame, ref_patch: str
) -> pl.DataFrame:
    """First R clock quantiles, casts per game, share near fights, R cooldown (ref patch)."""
    c = weighted(
        suff["ult_casts"].with_columns(pl.col("casts", "casts_near_fight").fill_null(0)),
        weights,
        ["champion"],
    )
    q = hist_quantiles(
        weighted(suff["ult_first_hist"], weights, ["champion", "bin"]), ["champion"], CLOCK_BIN
    )
    cd = (
        champions.filter(pl.col("patch") == ref_patch)
        .select("champion", "r_cooldown")
        .unique("champion")
    )
    return (
        c.join(
            q.select(
                "champion",
                pl.col("p25").alias("first_r_p25"),
                pl.col("p50").alias("first_r_p50"),
                pl.col("p75").alias("first_r_p75"),
            ),
            on="champion",
            how="left",
        )
        .join(cd, on="champion", how="left")
        .with_columns(
            casts_per_game=pl.col("casts_eff") / pl.col("games_eff"),
            near_fight_share=pl.col("casts_near_fight_eff") / pl.col("casts_eff"),
            n=pl.col("games"),
            low_data=low_data(pl.col("games")),
        )
        .select(
            "champion",
            "n",
            "first_r_p25",
            "first_r_p50",
            "first_r_p75",
            "casts_per_game",
            "near_fight_share",
            "r_cooldown",
            "low_data",
        )
        .sort("champion")
    )
