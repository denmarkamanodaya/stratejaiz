"""Map tables: heatmaps, jungle_paths, jungler_location_priors, gank_windows (P4). Pure.

GRID logs no ordinary jungle camps (only scuttlers and epic monsters) and positions only at
events, so jungle paths and whereabouts come from the jungler's event positions (level-ups,
purchases outside base, abilities, kills). They are framed as "where the jungler was seen".
"""

from __future__ import annotations

import math

import polars as pl

from stratejaiz.model.zones import MAP_MAX, zone_expr
from stratejaiz.stats.core import (
    hist_quantiles,
    low_data,
    to_bin,
    weighted,
    with_latest_names,
)
from stratejaiz.stats.inputs import Silver, phase_of, players, zone_of_kill

HEX_WIDTH = 500.0
HEX_SIZE = HEX_WIDTH / math.sqrt(3)  # pointy-top hex: width = sqrt(3) * size
EARLY_END_S = 900
CLOCK_BIN = 30
GANK_WINDOW_S = 60
PRIOR_ALPHA = 0.5  # per-zone smoothing for location probabilities
LANE_ZONES = {"top_lane": "top", "mid_lane": "mid", "bot_lane": "bot"}


def hex_cell(x: pl.Expr, y: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    """Axial (q, r) of the 500-unit pointy-top hex containing (x, y), by cube rounding."""
    qf = (math.sqrt(3) / 3 * x - y / 3) / HEX_SIZE
    rf = (2 / 3 * y) / HEX_SIZE
    sf = -qf - rf
    q, r, s = qf.round(), rf.round(), sf.round()
    dq, dr, ds = (q - qf).abs(), (r - rf).abs(), (s - sf).abs()
    q_fix = pl.when((dq > dr) & (dq > ds)).then(-r - s).otherwise(q)
    r_fix = pl.when((dq > dr) & (dq > ds)).then(r).when(dr > ds).then(-q - s).otherwise(r)
    return q_fix.cast(pl.Int64), r_fix.cast(pl.Int64)


def hex_center(q: pl.Expr, r: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    """Map coordinates of a hex centre (for the SVG layer)."""
    return HEX_SIZE * math.sqrt(3) * (q + r / 2), HEX_SIZE * 1.5 * r


def relative_zone(zone: pl.Expr, side: pl.Expr) -> pl.Expr:
    """Zone named from the player's side: own/enemy jungle and base, lanes and rivers as is."""
    own = pl.when(side == "blue").then(pl.lit("blue")).otherwise(pl.lit("red"))
    jungle = zone.str.extract(r"^jungle_(blue|red)_(top|bot)$", 1)
    lane_part = zone.str.extract(r"^jungle_(blue|red)_(top|bot)$", 2)
    base = zone.str.extract(r"^base_(blue|red)$", 1)
    return (
        pl.when(jungle.is_not_null())
        .then(
            pl.when(jungle == own).then(pl.lit("own_jungle_")).otherwise(pl.lit("enemy_jungle_"))
            + lane_part
        )
        .when(base.is_not_null())
        .then(pl.when(base == own).then(pl.lit("own_base")).otherwise(pl.lit("enemy_base")))
        .otherwise(zone)
    )


# -- heatmaps ------------------------------------------------------------------------------


def heatmaps_suff(s: Silver) -> pl.DataFrame:
    """Kill and death counts per champion x role x phase x 500-unit hex."""
    k = zone_of_kill(s).filter(pl.col("x").is_not_null())
    q, r = hex_cell(pl.col("x"), pl.col("y"))
    k = k.with_columns(q=q, r=r, phase=phase_of(pl.col("clock_s")))
    out = []
    for kind, who in (("kill", "killer"), ("death", "victim")):
        out.append(
            k.group_by(
                "patch",
                pl.col(f"{who}_champion").alias("champion"),
                pl.col(f"{who}_role").alias("role"),
                "phase",
                pl.lit(kind).alias("kind"),
                "q",
                "r",
            ).len("n")
        )
    return pl.concat(out)


def mirror_to_blue[P: (pl.Expr, float)](x: P, y: P) -> tuple[P, P]:
    """Red-side spot seen from blue: (x, y) -> (MAP_MAX - y, MAP_MAX - x). It swaps the bases and
    keeps every lane its own (top stays top), so red and blue habits can be pooled (D-137).

    The one map mirror for every red-side position (audit H7, M13). It is its own inverse, so
    the advice layer turns a blue-view spot back to the red side with the same call. Works on
    Polars expressions and on plain numbers.
    """
    return MAP_MAX - y, MAP_MAX - x


def blue_view(x: pl.Expr, y: pl.Expr, is_red: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    """Positions turned to the acting team's view (own base in the blue corner): red-side rows
    go through `mirror_to_blue`, blue-side rows stay as they are."""
    mx, my = mirror_to_blue(x, y)
    return pl.when(is_red).then(mx).otherwise(x), pl.when(is_red).then(my).otherwise(y)


def fight_spots_suff(s: Silver) -> pl.DataFrame:
    """Kills and deaths per champion x role x phase x hex, seen from blue: red-side events are
    mirrored first, so a champion's usual fight spots keep their side (unlike `heatmaps`)."""
    k = zone_of_kill(s).filter(pl.col("x").is_not_null())
    out = []
    for who in ("killer", "victim"):
        bx, by = blue_view(pl.col("x"), pl.col("y"), pl.col(f"{who}_side") == "red")
        e = k.with_columns(bx=bx, by=by)
        q, r = hex_cell(pl.col("bx"), pl.col("by"))
        out.append(
            e.with_columns(q=q, r=r, phase=phase_of(pl.col("clock_s")))
            .group_by(
                "patch",
                pl.col(f"{who}_champion").alias("champion"),
                pl.col(f"{who}_role").alias("role"),
                "phase",
                pl.lit("fight").alias("kind"),
                "q",
                "r",
            )
            .len("n")
        )
    keys = ["patch", "champion", "role", "phase", "kind", "q", "r"]
    return pl.concat(out).group_by(keys).agg(pl.col("n").sum())


def heatmaps_final(suff: pl.DataFrame, weights: pl.DataFrame) -> pl.DataFrame:
    """Weighted counts per hex with its centre, and the hex's share of that champion's events."""
    keys = ["champion", "role", "phase", "kind"]
    w = weighted(suff, weights, [*keys, "q", "r"])
    x, y = hex_center(pl.col("q"), pl.col("r"))
    return (
        w.with_columns(
            x=x,
            y=y,
            share=pl.col("n_eff") / pl.col("n_eff").sum().over(keys),
            n_total=pl.col("n").sum().over(keys),
        )
        .with_columns(low_data=low_data(pl.col("n_total")))
        .sort(*keys, "q", "r")
    )


# -- junglers ------------------------------------------------------------------------------


def _jungler_positions(s: Silver) -> pl.DataFrame:
    p = (
        players(s)
        .filter(pl.col("role") == "jungle")
        .select("game_id", "player_id", "player_name", "team_id", "side", "patch")
    )
    pos = s.positions.filter(pl.col("clock_s") <= EARLY_END_S).join(p, on=["game_id", "player_id"])
    return pos.with_columns(
        zone_rel=relative_zone(zone_expr(pl.col("x"), pl.col("y")), pl.col("side"))
    ).sort("clock_s")


def jungle_paths_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Start side, first three jungle areas seen, and first gank lane/clock per jungler-game."""
    pos = _jungler_positions(s).filter(pl.col("zone_rel").str.contains("jungle"))
    seen = pos.unique(["game_id", "player_id", "zone_rel"], keep="first", maintain_order=True)
    paths = seen.group_by(
        "game_id", "player_id", "player_name", "team_id", "patch", maintain_order=True
    ).agg(
        pl.col("zone_rel").first().alias("start"),
        pl.col("zone_rel").head(3).str.join(" > ").alias("path"),
    )
    k = zone_of_kill(s).filter(pl.col("clock_s") <= EARLY_END_S)
    jg = (
        players(s)
        .filter(pl.col("role") == "jungle")
        .select("game_id", "player_id", "player_name", "team_id", "patch")
    )
    involved = (
        pl.concat(
            [
                k.select("game_id", "clock_s", "zone", pl.col("killer_id").alias("player_id")),
                k.select(
                    "game_id", "clock_s", "zone", pl.col("assists").alias("player_id")
                ).explode("player_id"),
            ]
        )
        .join(jg, on=["game_id", "player_id"])
        .filter(pl.col("zone").is_in(list(LANE_ZONES)))
    )
    gank = (
        involved.sort("clock_s")
        .group_by("game_id", "player_id", "player_name", "team_id", "patch")
        .first()
    )
    gank = gank.with_columns(lane=pl.col("zone").replace_strict(LANE_ZONES))
    keys = ["patch", "team_id", "player_id", "player_name"]  # name is dropped on read (L13)
    return {
        "jungle_start": paths.group_by(*keys, "start").len("n"),
        "jungle_path3": paths.group_by(*keys, "path").len("n"),
        "jungle_first_gank": gank.group_by(
            *keys, "lane", to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")
        ).len("n"),
        "jungle_games": jg.group_by(*keys).len("n"),
    }


def jungle_paths_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, by: str
) -> pl.DataFrame:
    """Per jungler (`by='player'`) or per team: start-side shares, top path, first gank lane.

    Players group by id; `player_name` is their newest name (renamed players stay one row).
    """
    keys = ["team_id", "player_id"] if by == "player" else ["team_id"]
    games = weighted(suff["jungle_games"], weights, keys).select(
        *keys, pl.col("n").alias("games"), pl.col("n_eff").alias("games_eff")
    )
    start = (
        weighted(suff["jungle_start"], weights, [*keys, "start"])
        .pivot(on="start", index=keys, values="n_eff")
        .fill_null(0)
    )
    top_path = (
        weighted(suff["jungle_path3"], weights, [*keys, "path"])
        .sort("n_eff", descending=True)
        .group_by(keys, maintain_order=True)
        .first()
        .select(*keys, pl.col("path").alias("top_path"), pl.col("n").alias("top_path_n"))
    )
    gw = weighted(suff["jungle_first_gank"], weights, [*keys, "lane", "bin"])
    lane = (
        gw.group_by(*keys, "lane")
        .agg(pl.col("n_eff").sum())
        .pivot(on="lane", index=keys, values="n_eff")
    )
    clock = hist_quantiles(gw, keys, CLOCK_BIN, (0.5,)).select(
        *keys, pl.col("p50").alias("first_gank_p50")
    )
    out = (
        games.join(start, on=keys, how="left")
        .join(top_path, on=keys, how="left")
        .join(
            lane.rename({c: f"first_gank_{c}" for c in ("top", "mid", "bot")}, strict=False),
            on=keys,
            how="left",
        )
        .join(clock, on=keys, how="left")
    )
    share_cols = [
        c
        for c in out.columns
        if c.startswith(("own_jungle", "enemy_jungle", "first_gank_")) and c != "first_gank_p50"
    ]
    out = out.with_columns(
        *((pl.col(c).fill_null(0) / pl.col("games_eff")).alias(c) for c in share_cols),
        low_data=low_data(pl.col("games")),
    ).rename({"games": "n"})
    if by == "player":
        out = with_latest_names(out, suff["jungle_games"])
    return out.sort(keys)


def jungler_location_suff(s: Silver) -> pl.DataFrame:
    """Jungler sightings per 30 s x side-relative zone (first 15 minutes)."""
    pos = _jungler_positions(s).with_columns(t=to_bin(pl.col("clock_s"), CLOCK_BIN) * CLOCK_BIN)
    return pos.group_by("patch", "team_id", "player_id", "player_name", "t", "zone_rel").len("n")


def jungler_location_final(suff: pl.DataFrame, weights: pl.DataFrame, by: str) -> pl.DataFrame:
    """P(zone | t) per jungler or team, smoothed with 0.5 raw sightings per zone.

    The pseudo-count is scaled by n_eff / n, so heavy patch decay does not flatten the estimate.
    Players group by id with their newest name, like `jungle_paths_final`.
    """
    keys = ["team_id", "player_id"] if by == "player" else ["team_id"]
    w = weighted(suff, weights, [*keys, "t", "zone_rel"])
    zones = w["zone_rel"].unique().len()
    grp = [*keys, "t"]
    alpha = PRIOR_ALPHA * pl.col("n_eff").sum().over(grp) / pl.col("n").sum().over(grp)
    out = w.with_columns(
        p=(pl.col("n_eff") + alpha) / (pl.col("n_eff").sum().over(grp) + alpha * zones),
        n_t=pl.col("n").sum().over(grp),
    ).with_columns(low_data=low_data(pl.col("n_t")))
    if by == "player":
        out = with_latest_names(out, suff)
    return out.sort(*keys, "t", "p", descending=[False] * (len(keys) + 1) + [True])


def gank_windows_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Per team x lane x 30 s: games where their jungler joined a lane kill within 60 s."""
    jg = (
        players(s)
        .filter(pl.col("role") == "jungle")
        .select("game_id", "player_id", "team_id", "patch", "duration_s")
    )
    k = zone_of_kill(s).filter(
        pl.col("clock_s") <= EARLY_END_S + GANK_WINDOW_S, pl.col("zone").is_in(list(LANE_ZONES))
    )
    involved = (
        pl.concat(
            [
                k.select("game_id", "clock_s", "zone", pl.col("killer_id").alias("player_id")),
                k.select(
                    "game_id", "clock_s", "zone", pl.col("assists").alias("player_id")
                ).explode("player_id"),
            ]
        )
        .join(jg, on=["game_id", "player_id"])
        .with_columns(lane=pl.col("zone").replace_strict(LANE_ZONES))
    )
    ticks = pl.DataFrame({"t": list(range(0, EARLY_END_S + 1, CLOCK_BIN))}, schema={"t": pl.Int64})
    hits = (
        involved.join(ticks, how="cross")
        .filter(
            (pl.col("clock_s") >= pl.col("t")) & (pl.col("clock_s") < pl.col("t") + GANK_WINDOW_S)
        )
        .unique(["game_id", "team_id", "lane", "t"])
    )
    alive = jg.join(ticks, how="cross").filter(pl.col("duration_s") >= pl.col("t"))
    return {
        "gank_hits": hits.group_by("patch", "team_id", "lane", "t").len("n"),
        "gank_games": alive.group_by("patch", "team_id", "t").len("n"),
    }


def gank_windows_final(suff: dict[str, pl.DataFrame], weights: pl.DataFrame) -> pl.DataFrame:
    """P(that team's jungler is involved in a kill in the lane within the next 60 s)."""
    hits = weighted(suff["gank_hits"], weights, ["team_id", "lane", "t"])
    games = weighted(suff["gank_games"], weights, ["team_id", "t"]).select(
        "team_id", "t", pl.col("n").alias("games"), pl.col("n_eff").alias("games_eff")
    )
    lanes = pl.DataFrame({"lane": list(LANE_ZONES.values())})
    return (
        games.join(lanes, how="cross")
        .join(
            hits.select("team_id", "lane", "t", "n", "n_eff"),
            on=["team_id", "lane", "t"],
            how="left",
        )
        .with_columns(pl.col("n", "n_eff").fill_null(0))
        .with_columns(
            p_gank=pl.col("n_eff") / pl.col("games_eff"), low_data=low_data(pl.col("games"))
        )
        .rename({"n": "n_hits"})
        .sort("team_id", "lane", "t")
    )
