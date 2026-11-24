"""Bronze -> silver tables (P2). Pure Polars: frames in, frames out; no env, no file IO.

Tables and grains are in docs/02-architecture.md ("Key tables"). Roles come from `model/roles.py`.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.model.zones import zone_expr

FRAME_STEP_S = 30
# Every as-of join below sorts both sides by `t` first, so sortedness holds within each `by`
# group; Polars cannot verify that itself when `by` is given, hence check_sortedness=False.
BARON_BUFF_S = 180
ELDER_BUFF_S = 150

DRAGON_TYPES = ("Infernal", "Mountain", "Ocean", "Cloud", "Hextech", "Chemtech")
_OBJECTIVE_PATTERNS: dict[str, str] = {
    "dragon": r"-completed-slay(" + "|".join(DRAGON_TYPES) + r")Drake$",
    "elder": r"-completed-slayElderDragon$",
    "void_grub": r"-completed-slayVoidGrub$",
    "herald": r"-completed-slayRiftHerald$",
    "baron": r"-completed-slayBaron$",
    "atakhan": r"-completed-slay(Voracious|Ruinous|Thornbound)Atakhan$",
    "scuttle": r"-completed-slayRiftScuttler(Top|Bot)$",
    # Patch 15 names plates `...PlateTop`; patch 16 adds the turret tier (`...PlateTop2`), as
    # plates moved onto all three tiers (up to 45 per team). The tier, when present, is `subtype`.
    "plate": r"-completed-destroyTurretPlate(Top|Mid|Bot)(\d?)$",
}


MIN_GAME_S = 600
SPAWN_TOLERANCE_S = 10
# Earliest legal kill clock per monster (first spawns; data floors match, LEARNING.md 2026-11-23).
SPAWN_S: dict[str, int] = {
    r"-completed-slay\w+Drake$": 300,
    r"-completed-slayVoidGrub$": 360,
    r"-completed-slayRiftScuttler(Top|Bot)$": 180,
    r"-completed-slayRiftHerald$": 900,
    r"-completed-slayBaron$": 1200,
}


def excluded_games(final_box: pl.DataFrame, events: pl.DataFrame) -> pl.DataFrame:
    """Games left out of silver, with a reason (D-65, D-73).

    - `roster`: teams do not field exactly 5 + 5 played players;
    - `short`: under 10 minutes of game clock (remakes, forfeits);
    - `clock`: a monster slain before it can spawn (`SPAWN_S`), so the game clock is unreliable.
    """
    counts = final_box.filter(pl.col("played")).group_by("game_id", "team_id").len()
    bad = counts.filter(pl.col("len") != 5).select("game_id")
    teams = counts.group_by("game_id").len().filter(pl.col("len") != 2).select("game_id")
    short = final_box.filter(pl.col("duration_s") < MIN_GAME_S).select("game_id")
    early = pl.any_horizontal(
        pl.col("type").str.contains(pattern) & (pl.col("clock_s") < spawn - SPAWN_TOLERANCE_S)
        for pattern, spawn in SPAWN_S.items()
    )
    clock = events.filter(early).select("game_id")
    return pl.concat([
        pl.concat([bad, teams]).with_columns(reason=pl.lit("roster")),
        short.with_columns(reason=pl.lit("short")),
        clock.with_columns(reason=pl.lit("clock")),
    ]).unique("game_id", keep="first").sort("game_id")  # fmt: skip


def games(final_box: pl.DataFrame, meta_games: pl.DataFrame) -> pl.DataFrame:
    """One row per game: series, number, patch, start, duration, sides and winner."""
    teams = (
        final_box.filter(pl.col("played"))
        .group_by("game_id", "team_id", "side")
        .agg(
            pl.col("series_id").first(),
            pl.col("game_number").first(),
            pl.col("duration_s").first(),
            pl.col("won").first(),
            pl.col("team_name").first(),
        )
    )
    blue = teams.filter(pl.col("side") == "blue").select(
        "game_id", "series_id", "game_number", "duration_s",
        pl.col("team_id").alias("blue_team_id"), pl.col("team_name").alias("blue_team"),
        pl.col("won").alias("blue_won"),
    )  # fmt: skip
    red = teams.filter(pl.col("side") == "red").select(
        "game_id", pl.col("team_id").alias("red_team_id"), pl.col("team_name").alias("red_team")
    )
    meta = meta_games.select(
        pl.col("game_id").cast(pl.String), pl.col("patch").cast(pl.String),
        pl.col("started_at").alias("start"),
    )  # fmt: skip
    return (
        blue.join(red, on="game_id")
        .join(meta, on="game_id", how="left")
        .with_columns(
            winner_team_id=pl.when(pl.col("blue_won"))
            .then(pl.col("blue_team_id"))
            .otherwise(pl.col("red_team_id"))
        )
        .drop("blue_won")
        .sort("series_id", "game_number")
    )


def item_names(events: pl.DataFrame) -> pl.DataFrame:
    """Corpus-wide item id -> name. GRID item ids are global with one name each (LEARNING.md)."""
    return (
        events.filter(pl.col("target_type") == "item", pl.col("target_name").is_not_null())
        .group_by("target_id")
        .agg(pl.col("target_name").mode().first().alias("item_name"))
    )


def purchases(events: pl.DataFrame) -> pl.DataFrame:
    """Buys and sells per player, with undone purchases removed (D-64) and names filled."""
    kinds = {"player-purchased-item": "buy", "player-sold-item": "sell"}
    return (
        events.filter(pl.col("type").is_in(list(kinds)), ~pl.col("reverted"))
        .join(item_names(events), on="target_id", how="left")
        .select(
            "game_id",
            "clock_s",
            pl.col("actor_id").alias("player_id"),
            pl.col("actor_team_id").alias("team_id"),
            pl.col("target_id").alias("item_id"),
            pl.coalesce("target_name", "item_name").alias("item"),
            pl.col("type").replace_strict(kinds).alias("kind"),
        )
        .sort("game_id", "clock_s")
    )


def _tower_parts() -> list[pl.Expr]:
    parts = pl.col("target_id").str.split("-")
    return [
        pl.lit("tower").alias("objective"),
        parts.list.get(3, null_on_oob=True).alias("subtype"),  # tier 1-3, or base turret 1-2
        parts.list.get(2, null_on_oob=True).alias("lane"),  # top | mid | bot | base
    ]


def objectives(events: pl.DataFrame) -> pl.DataFrame:
    """Epic monsters, plates, towers, inhibitors and nexus, credited to a team (and player)."""
    cols = ["game_id", "clock_s", "team_id", "player_id", "objective", "subtype", "lane", "x", "y"]
    base = events.with_columns(
        team_id=pl.col("actor_team_id"),
        player_id=pl.when(pl.col("actor_type") == "player").then(pl.col("actor_id")),
    )
    frames = []
    for name, pattern in _OBJECTIVE_PATTERNS.items():
        match = base.filter(pl.col("type").str.contains(pattern))
        sub = pl.col("type").str.extract(pattern, 1)
        lane = (
            sub.str.to_lowercase()
            if name in {"plate", "scuttle"}
            else pl.lit(None, dtype=pl.String)
        )
        if name == "plate":
            sub = pl.col("type").str.extract(pattern, 2).replace("", None)
        frames.append(match.with_columns(pl.lit(name).alias("objective"), sub.alias("subtype"),
                                         lane.alias("lane")).select(cols))  # fmt: skip
    towers = base.filter(pl.col("type").str.ends_with("-destroyed-tower"))
    frames.append(towers.with_columns(_tower_parts()).select(cols))
    inhibs = base.filter(pl.col("type").str.ends_with("-destroyed-fortifier"))
    frames.append(
        inhibs.with_columns(
            pl.lit("inhibitor").alias("objective"),
            pl.lit(None, dtype=pl.String).alias("subtype"),
            pl.col("target_id").str.extract(r"(top|mid|bot)").alias("lane"),
        ).select(cols)
    )
    nexus = base.filter(pl.col("type").str.ends_with("-destroyed-base"))
    frames.append(
        nexus.with_columns(
            pl.lit("nexus").alias("objective"),
            pl.lit(None, dtype=pl.String).alias("subtype"),
            pl.lit(None, dtype=pl.String).alias("lane"),
        ).select(cols)
    )
    return pl.concat(frames).sort("game_id", "clock_s")


def kills(events: pl.DataFrame) -> pl.DataFrame:
    """Champion kills with the victim's position (killer's when missing) and its zone."""
    return (
        events.filter(pl.col("type") == "player-killed-player")
        .with_columns(
            x=pl.coalesce("target_x", "x"),
            y=pl.coalesce("target_y", "y"),
        )
        .select(
            "game_id",
            "clock_s",
            pl.col("actor_id").alias("killer_id"),
            pl.col("actor_team_id").alias("killer_team_id"),
            pl.col("target_id").alias("victim_id"),
            "assists",
            "x",
            "y",
            zone_expr(pl.col("x"), pl.col("y")).alias("zone"),
        )
        .sort("game_id", "clock_s")
    )


def _frame_grid(games_df: pl.DataFrame, participants_df: pl.DataFrame) -> pl.DataFrame:
    grid = games_df.select(
        "game_id",
        pl.int_ranges(0, pl.col("duration_s") + 1, FRAME_STEP_S).alias("t"),
    ).explode("t")
    return participants_df.select("game_id", "player_id", "team_id").join(grid, on="game_id")


def _positions(events: pl.DataFrame) -> pl.DataFrame:
    """Every known (player, clock, x, y) from event actors and kill victims, base included."""
    actor = events.filter(pl.col("actor_type") == "player", pl.col("x").is_not_null()).select(
        "game_id", pl.col("actor_id").alias("player_id"), "clock_s", "x", "y"
    )
    victim = events.filter(pl.col("target_type") == "player", pl.col("target_x").is_not_null())
    victim = victim.select(
        "game_id", pl.col("target_id").alias("player_id"), "clock_s",
        pl.col("target_x").alias("x"), pl.col("target_y").alias("y"),
    )  # fmt: skip
    return pl.concat([actor, victim]).sort("clock_s")


def frames(
    games_df: pl.DataFrame,
    participants_df: pl.DataFrame,
    snapshots: pl.DataFrame,
    events: pl.DataFrame,
) -> pl.DataFrame:
    """Per player per 30 s: gold, xp, level, K/D/A (as-of snapshot) and last known position."""
    grid = _frame_grid(games_df, participants_df).sort("t")
    snaps = snapshots.select(
        "game_id", "player_id", pl.col("clock_s").alias("t"), "total_gold",
        pl.col("money").alias("gold"), "xp", "kills", "deaths", "assists",
    ).sort("t")  # fmt: skip
    ups = (
        events.filter(pl.col("type") == "player-completed-increaseLevel")
        .select("game_id", pl.col("actor_id").alias("player_id"), pl.col("clock_s").alias("t"))
        .sort("t")
        .with_columns(level=pl.int_range(2, pl.len() + 2).over("game_id", "player_id"))
    )
    pos = _positions(events).rename({"clock_s": "t"})
    keys = ["game_id", "player_id"]
    out = (
        grid.join_asof(snaps, on="t", by=keys, strategy="backward", check_sortedness=False)
        .join_asof(ups, on="t", by=keys, strategy="backward", check_sortedness=False)
        .join_asof(pos, on="t", by=keys, strategy="backward", check_sortedness=False)
        .with_columns(pl.col("level").fill_null(1))
        .with_columns(
            pl.col(c).fill_null(0) for c in ("total_gold", "xp", "kills", "deaths", "assists")
        )
        .with_columns(zone=zone_expr(pl.col("x"), pl.col("y")))
    )
    return out.sort("game_id", "player_id", "t")


def _cumulative_objectives(grid: pl.DataFrame, objectives_df: pl.DataFrame) -> pl.DataFrame:
    counted = {"tower": "towers", "plate": "plates", "inhibitor": "inhibs", "dragon": "dragons",
               "void_grub": "grubs", "herald": "herald"}  # fmt: skip
    out = grid
    for objective, column in counted.items():
        hits = (
            objectives_df.filter(pl.col("objective") == objective, pl.col("team_id").is_not_null())
            .select("game_id", "team_id", pl.col("clock_s").alias("t"))
            .sort("t")
            .with_columns(pl.int_range(1, pl.len() + 1).over("game_id", "team_id").alias(column))
        )
        out = out.sort("t").join_asof(
            hits, on="t", by=["game_id", "team_id"], strategy="backward", check_sortedness=False
        )
        out = out.with_columns(pl.col(column).fill_null(0))
    return out


def _buff_on(grid: pl.DataFrame, objectives_df: pl.DataFrame, name: str, secs: int) -> pl.Series:
    kills_ = (
        objectives_df.filter(pl.col("objective") == name)
        .select("game_id", "team_id", pl.col("clock_s").alias("t"), pl.col("clock_s").alias("at"))
        .sort("t")
    )
    joined = grid.sort("t").join_asof(kills_, on="t", by=["game_id", "team_id"],
                                      strategy="backward", check_sortedness=False)  # fmt: skip
    return joined.select(
        "game_id", "team_id", "t",
        ((pl.col("t") - pl.col("at")) < secs).fill_null(False).alias(f"{name}_on"),
    )  # fmt: skip


def team_frames(
    games_df: pl.DataFrame, frames_df: pl.DataFrame, objectives_df: pl.DataFrame
) -> pl.DataFrame:
    """Per team per 30 s: summed gold/xp/kills, cumulative objectives, Baron/Elder buff flags."""
    summed = frames_df.group_by("game_id", "team_id", "t").agg(
        pl.col("total_gold").sum().alias("gold"), pl.col("xp").sum(), pl.col("kills").sum()
    )
    out = _cumulative_objectives(summed, objectives_df)
    for name, secs in (("baron", BARON_BUFF_S), ("elder", ELDER_BUFF_S)):
        out = out.join(_buff_on(summed, objectives_df, name, secs), on=["game_id", "team_id", "t"])
    won = games_df.select("game_id", pl.col("winner_team_id"))
    return (
        out.join(won, on="game_id")
        .with_columns(won=pl.col("team_id") == pl.col("winner_team_id"))
        .drop("winner_team_id")
        .sort("game_id", "team_id", "t")
    )


def series_draft(games_df: pl.DataFrame, draft: pl.DataFrame) -> pl.DataFrame:
    """Per series x game number: ordered picks and bans, and the hard-Fearless lock set (D-16).

    `fearless_locked` = every champion either team picked in an earlier game of the series.
    """
    ordered = draft.join(games_df.select("game_id", "series_id", "game_number", "blue_team_id"),
                         on="game_id").sort("game_id", "seq")  # fmt: skip
    per_game = ordered.group_by("series_id", "game_number", "game_id").agg(
        pl.col("champion").filter(pl.col("action") == "pick").alias("picks"),
        pl.col("champion").filter(pl.col("action") == "ban").alias("bans"),
        pl.col("champion")
        .filter((pl.col("action") == "pick") & (pl.col("team_id") == pl.col("blue_team_id")))
        .alias("blue_picks"),
        pl.col("champion")
        .filter((pl.col("action") == "pick") & (pl.col("team_id") != pl.col("blue_team_id")))
        .alias("red_picks"),
    )
    per_game = per_game.sort("series_id", "game_number")
    locked = []
    for series in per_game.partition_by("series_id", maintain_order=True):
        seen: list[str] = []
        for picks in series["picks"].to_list():
            locked.append(sorted(set(seen)))
            seen.extend(picks)
    return per_game.with_columns(pl.Series("fearless_locked", locked, dtype=pl.List(pl.String)))
