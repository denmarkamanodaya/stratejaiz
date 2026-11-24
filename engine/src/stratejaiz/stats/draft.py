"""Draft tables: draft_priority, draft_priors, player_pools, meta_context (P4). Pure.

Draft phases follow the 20-action pro draft: actions 1-6 bans (B1-B3 per team), 7-12 picks
(P1-P3), 13-16 bans (B4-B5), 17-20 picks (P4-P5). `slot` is the team's k-th pick or ban.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import low_data, weighted, with_latest_names
from stratejaiz.stats.inputs import Silver, players

PRIOR_GAMES = 10.0  # league-average pseudo-games behind each team's draft prior
POOL_MIN_GAMES = 3


def draft_actions(s: Silver) -> pl.DataFrame:
    """Bronze draft actions with patch, game number, phase label and team-relative slot."""
    g = s.games.filter(pl.col("patch").is_not_null()).select("game_id", "patch", "game_number")
    phase = (
        pl.when((pl.col("action") == "ban") & (pl.col("seq") <= 6))
        .then(pl.lit("B1-B3"))
        .when((pl.col("action") == "pick") & (pl.col("seq") <= 12))
        .then(pl.lit("P1-P3"))
        .when(pl.col("action") == "ban")
        .then(pl.lit("B4-B5"))
        .otherwise(pl.lit("P4-P5"))
    )
    return (
        s.draft.filter(pl.col("champion").is_not_null(), pl.col("champion") != "")
        .join(g, on="game_id")
        .sort("seq")
        .with_columns(
            phase=phase, slot=pl.int_range(1, pl.len() + 1).over("game_id", "team_id", "action")
        )
    )


def _team_games(s: Silver) -> pl.DataFrame:
    g = s.games.filter(pl.col("patch").is_not_null())
    return pl.concat(
        [
            g.select("patch", "game_number", pl.col("blue_team_id").alias("team_id")),
            g.select("patch", "game_number", pl.col("red_team_id").alias("team_id")),
        ]
    )


def draft_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Draft action counts by team, phase, slot and game number, plus team/league game counts."""
    a = draft_actions(s)
    tg = _team_games(s)
    return {
        "draft_team_phase": a.group_by(
            "patch", "team_id", "game_number", "action", "phase", "champion"
        ).len("n"),
        "draft_team_slot": a.group_by(
            "patch", "team_id", "game_number", "action", "slot", "champion"
        ).len("n"),
        "draft_league_slot": a.group_by("patch", "game_number", "action", "slot", "champion").len(
            "n"
        ),
        "draft_team_games": tg.group_by("patch", "team_id", "game_number").len("n"),
        "draft_league_games": tg.group_by("patch", "game_number").len("n"),
    }


def draft_priority_final(suff: dict[str, pl.DataFrame], weights: pl.DataFrame) -> pl.DataFrame:
    """Per team x game number (and '*' = all) x action x phase x champion: rate per team game."""
    keys = ["team_id", "game_number", "action", "phase", "champion"]
    by_game = weighted(
        suff["draft_team_phase"].with_columns(pl.col("game_number").cast(pl.String)), weights, keys
    )
    all_games = weighted(
        suff["draft_team_phase"].drop("game_number"), weights, keys[:1] + keys[2:]
    ).with_columns(game_number=pl.lit("*"))
    games = weighted(
        suff["draft_team_games"].with_columns(pl.col("game_number").cast(pl.String)),
        weights,
        ["team_id", "game_number"],
    )
    games_all = weighted(
        suff["draft_team_games"].drop("game_number"), weights, ["team_id"]
    ).with_columns(game_number=pl.lit("*"))
    g = pl.concat([games, games_all.select(games.columns)]).select(
        "team_id",
        "game_number",
        pl.col("n").alias("team_games"),
        pl.col("n_eff").alias("team_games_eff"),
    )
    return (
        pl.concat([by_game, all_games.select(by_game.columns)])
        .join(g, on=["team_id", "game_number"])
        .with_columns(
            rate=pl.col("n_eff") / pl.col("team_games_eff"), low_data=low_data(pl.col("team_games"))
        )
        .sort("team_id", "game_number", "action", "phase", "rate", descending=[False] * 4 + [True])
    )


def draft_priors_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, team_weights: pl.DataFrame
) -> pl.DataFrame:
    """P(team picks/bans champion X with its k-th action in game n), shrunk to the league rate.

    Team counts use the team's own patch weights; the league rate uses the global ones.
    """
    tk = ["team_id", "game_number", "action", "slot", "champion"]
    team = weighted(suff["draft_team_slot"], team_weights, tk)
    league = weighted(suff["draft_league_slot"], weights, tk[1:]).select(
        *tk[1:], pl.col("n_eff").alias("league_eff")
    )
    lg = weighted(suff["draft_league_games"], weights, ["game_number"]).select(
        "game_number", pl.col("n_eff").alias("league_games_eff")
    )
    tg = weighted(suff["draft_team_games"], team_weights, ["team_id", "game_number"]).select(
        "team_id",
        "game_number",
        pl.col("n").alias("team_games"),
        pl.col("n_eff").alias("team_games_eff"),
    )
    p_league = pl.col("league_eff") / pl.col("league_games_eff")
    return (
        team.join(league, on=tk[1:])
        .join(lg, on="game_number")
        .join(tg, on=["team_id", "game_number"])
        .with_columns(p_league=p_league)
        .with_columns(
            p=(pl.col("n_eff") + PRIOR_GAMES * pl.col("p_league"))
            / (pl.col("team_games_eff") + PRIOR_GAMES),
            low_data=low_data(pl.col("team_games")),
        )
        .select(*tk, "n", "team_games", "p", "p_league", "low_data")
        .sort("team_id", "game_number", "action", "slot", "p", descending=[False] * 4 + [True])
    )


def unlocked_pool(pools: pl.DataFrame, player_id: str, locked: list[str]) -> pl.DataFrame:
    """A player's pool minus the series' hard-Fearless lock set (D-16), most played first."""
    return pools.filter(pl.col("player_id") == player_id, ~pl.col("champion").is_in(locked)).sort(
        "n_eff", descending=True
    )


def player_pools_suff(s: Silver) -> pl.DataFrame:
    """Games and wins per player x champion x role."""
    p = players(s)
    return p.group_by("patch", "player_id", "player_name", "team_id", "champion", "role").agg(
        pl.len().alias("n"), pl.col("won").sum().alias("wins")
    )


def player_pools_final(suff: pl.DataFrame, weights: pl.DataFrame) -> pl.DataFrame:
    """Per player x champion: n, WR, share of the player's games; plus pool depth (n >= 3).

    Rows group by player id and carry the player's newest name, so a renamed player keeps one
    pool. "Still unlocked at game N" is the pool minus the series' Fearless lock set (applied at
    query time from `series_draft.fearless_locked`).
    """
    w = weighted(suff, weights, ["player_id", "champion"])
    out = w.with_columns(
        wr=pl.col("wins") / pl.col("n"),
        share=pl.col("n_eff") / pl.col("n_eff").sum().over("player_id"),
        pool_depth=(pl.col("n") >= POOL_MIN_GAMES).sum().over("player_id"),
        player_games=pl.col("n").sum().over("player_id"),
        low_data=low_data(pl.col("n")),
    )
    return with_latest_names(out, suff).sort("player_id", "n_eff", descending=[False, True])


def meta_context_final(baseline_suff: dict[str, pl.DataFrame]) -> pl.DataFrame:
    """Per patch x champion: presence, pick rate, ban rate, WR (no weighting; one patch each)."""
    picks = (
        baseline_suff["baseline_picks"]
        .group_by("patch", "champion")
        .agg(pl.col("n").sum(), pl.col("wins").sum())
    )
    bans = baseline_suff["baseline_bans"]
    games = baseline_suff["patch_games"]
    return (
        picks.join(bans, on=["patch", "champion"], how="full", coalesce=True)
        .join(games, on="patch")
        .with_columns(pl.col("n", "wins", "bans").fill_null(0))
        .with_columns(
            pick_rate=pl.col("n") / pl.col("games"),
            ban_rate=pl.col("bans") / pl.col("games"),
            presence=(pl.col("n") + pl.col("bans")) / pl.col("games"),
            wr=pl.when(pl.col("n") > 0).then(pl.col("wins") / pl.col("n")),
            low_data=low_data(pl.col("n")),
        )
        .sort("patch", "presence", descending=[False, True])
    )


def draft_responses_table(s: Silver) -> pl.DataFrame:
    """Each team's next pick after an opponent picked a champion (D-127).

    For every opponent pick X in a game, the team's first pick that comes after it (by draft
    `seq`) is its response Y. Picks the team made before X never count. Rows: team_id, opp_champion,
    champion, picks (times Y answered X), n (times the team picked after facing X), all patches.
    """
    picks = s.draft.filter(
        pl.col("action") == "pick", pl.col("champion").is_not_null(), pl.col("champion") != ""
    ).select("game_id", "seq", "team_id", "champion")
    pairs = (
        picks.rename({"seq": "x_seq", "team_id": "x_team", "champion": "opp_champion"})
        .join(picks, on="game_id")
        .filter(pl.col("team_id") != pl.col("x_team"), pl.col("seq") > pl.col("x_seq"))
        .sort("seq")
        .group_by("game_id", "x_seq", maintain_order=True)
        .first()
    )
    counts = pairs.group_by("team_id", "opp_champion", "champion").agg(pl.len().alias("picks"))
    faced = pairs.group_by("team_id", "opp_champion").agg(pl.len().alias("n"))
    return (
        counts.join(faced, on=["team_id", "opp_champion"])
        .with_columns(pl.col("picks").cast(pl.Int64), pl.col("n").cast(pl.Int64))
        .sort("team_id", "opp_champion", "picks", descending=[False, False, True])
    )
