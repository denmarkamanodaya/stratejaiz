"""M4 action values and trigger tables (P5 task 5, docs/03-models.md "M4"). Pure.

For every team-frame: which macro actions the team took in the next 3 minutes, and how its M1
win probability moved. Values are associations among similar pro states (M3), never causal.
"""

from __future__ import annotations

import numpy as np
import polars as pl

HORIZON_S = 180
SKIRMISH_KILL_DIFF = 2
MIN_N = 15
BOOTSTRAP = 200
CI = (0.05, 0.95)
SEED = 20261123
EARLY_TRIGGER_S = 600
GOLD_SWING = 1000
OBJECTIVE_ACTIONS = {"dragon": "dragon", "void_grub": "grubs", "herald": "herald", "baron": "baron"}
LANES = ("top", "mid", "bot")
ACTIONS = (
    "baron",
    "dragon",
    "herald",
    "grubs",
    *(f"tower_{lane}" for lane in LANES),
    "skirmish",
    "reset_farm",
)
"""Priority order: a frame's primary action (M7) is the first one taken."""


def action_labels(
    states: pl.DataFrame, objectives: pl.DataFrame, kills: pl.DataFrame
) -> pl.DataFrame:
    """One boolean column per action for each state row (in `states` order), plus `primary`."""
    keys = states.select("game_id", "team_id", "enemy_id", "t").with_row_index("row")
    obj = (
        objectives.filter(pl.col("team_id").is_not_null())
        .with_columns(
            action=pl.when(pl.col("objective").is_in(list(OBJECTIVE_ACTIONS)))
            .then(pl.col("objective").replace_strict(OBJECTIVE_ACTIONS, default=None))
            .when(pl.col("objective").is_in(["plate", "tower"]) & pl.col("lane").is_in(list(LANES)))
            .then(pl.format("tower_{}", pl.col("lane")))
        )
        .filter(pl.col("action").is_not_null())
        .select("game_id", "team_id", "clock_s", "action")
    )
    hits = (
        keys.join(obj, on=["game_id", "team_id"])
        .filter((pl.col("clock_s") > pl.col("t")) & (pl.col("clock_s") <= pl.col("t") + HORIZON_S))
        .group_by("row")
        .agg(pl.col("action").unique())
    )
    k = kills.select("game_id", "clock_s", pl.col("killer_team_id").alias("k_team"))
    window = keys.join(k, on="game_id").filter(
        (pl.col("clock_s") > pl.col("t")) & (pl.col("clock_s") <= pl.col("t") + HORIZON_S)
    )
    skirm = window.group_by("row").agg(
        # Boolean sums are unsigned in Polars: cast before subtracting or negatives wrap around.
        (
            (pl.col("k_team") == pl.col("team_id")).sum().cast(pl.Int64)
            - (pl.col("k_team") == pl.col("enemy_id")).sum().cast(pl.Int64)
        ).alias("kill_diff")
    )
    out = keys.join(hits, on="row", how="left").join(skirm, on="row", how="left").sort("row")
    cols = {a: pl.col("action").list.contains(a).fill_null(False) for a in ACTIONS[:-2]}
    out = out.with_columns(**cols, skirmish=pl.col("kill_diff").fill_null(0) >= SKIRMISH_KILL_DIFF)
    out = out.with_columns(reset_farm=~pl.any_horizontal(list(ACTIONS[:-1])))
    primary = pl.when(pl.lit(False)).then(pl.lit(None, dtype=pl.String))
    for a in ACTIONS:
        primary = primary.when(pl.col(a)).then(pl.lit(a))
    return out.with_columns(primary=primary).select("row", *ACTIONS, "primary")


def future_wp(states: pl.DataFrame, wp: np.ndarray) -> np.ndarray:
    """M1 at t + 3 min for each row; the final result (0/1) when the game ends before that."""
    frame = states.select("game_id", "team_id", "t", "label").with_columns(wp=pl.Series(wp))
    ahead = frame.select(
        "game_id", "team_id", (pl.col("t") - HORIZON_S).alias("t"), pl.col("wp").alias("wp_next")
    )
    joined = frame.join(ahead, on=["game_id", "team_id", "t"], how="left")
    return (
        joined.select(pl.coalesce("wp_next", pl.col("label").cast(pl.Float64)))
        .to_series()
        .to_numpy()
    )


def action_values(
    rows: np.ndarray,
    labels: pl.DataFrame,
    delta: np.ndarray,
    series: np.ndarray,
    rng: np.random.Generator | None = None,
) -> list[dict]:
    """Mean dWP per action among the given neighbour rows, with a 90% interval by series.

    Actions with n < 15 neighbours are returned with `shown = false` and no estimate.
    """
    rng = rng or np.random.default_rng(SEED)
    lab = labels.select(ACTIONS).to_numpy()[rows]
    d, s = delta[rows], series[rows]
    out = []
    for j, action in enumerate(ACTIONS):
        took = lab[:, j]
        n = int(took.sum())
        row = {"action": action, "n": n, "shown": n >= MIN_N, "dwp": None, "ci90": None}
        if n >= MIN_N:
            dv, sv = d[took], s[took]
            uniq = np.unique(sv)
            boots = []
            for _ in range(BOOTSTRAP):
                pick = rng.choice(uniq, size=len(uniq), replace=True)
                vals = np.concatenate([dv[sv == u] for u in pick])
                boots.append(vals.mean())
            row["dwp"] = float(dv.mean())
            row["ci90"] = [float(np.quantile(boots, CI[0])), float(np.quantile(boots, CI[1]))]
        out.append(row)
    return out


def trigger_rows(
    states: pl.DataFrame,
    labels: pl.DataFrame,
    delta: np.ndarray,
    objectives: pl.DataFrame,
    kills_with_lanes: pl.DataFrame,
    wp: np.ndarray | None = None,
) -> pl.DataFrame:
    """One row per trigger hit: team, clock, the next-action labels, dWP and (if `wp` is given)
    the win chance 3 minutes later.

    Triggers: lane kill / death before 10:00 (per lane), first dragon lost, gold diff crossing
    +1,000 or -1,000. The frame used is the first 30 s tick at or after the trigger.
    """
    base = states.select("game_id", "team_id", "enemy_id", "t", "gold_diff").with_row_index("row")
    k = kills_with_lanes.filter(pl.col("clock_s") < EARLY_TRIGGER_S, pl.col("lane").is_not_null())
    trig = [
        k.select(
            "game_id",
            pl.col("killer_team_id").alias("team_id"),
            "clock_s",
            pl.format("kill_{}_before_10", "lane").alias("trigger"),
        ),
        k.select(
            "game_id",
            pl.col("victim_team_id").alias("team_id"),
            "clock_s",
            pl.format("death_{}_before_10", "lane").alias("trigger"),
        ),
    ]
    first_dragon = (
        objectives.filter(pl.col("objective") == "dragon", pl.col("team_id").is_not_null())
        .sort("clock_s")
        .group_by("game_id")
        .first()
    )
    lost = first_dragon.join(
        base.select("game_id", "team_id", "enemy_id").unique(),
        left_on=["game_id", "team_id"],
        right_on=["game_id", "enemy_id"],
    ).select(
        "game_id",
        pl.col("team_id_right").alias("team_id"),
        "clock_s",
        pl.lit("first_dragon_lost").alias("trigger"),
    )
    trig.append(lost)
    swing = base.sort("t").with_columns(
        prev=pl.col("gold_diff").shift(1).over("game_id", "team_id")
    )
    for sign, name in ((1, "gold_lead_crossed_1000"), (-1, "gold_deficit_crossed_1000")):
        crossed = swing.filter(
            (sign * pl.col("prev") < GOLD_SWING) & (sign * pl.col("gold_diff") >= GOLD_SWING)
        )
        trig.append(
            crossed.select(
                "game_id", "team_id", pl.col("t").alias("clock_s"), pl.lit(name).alias("trigger")
            )
        )
    events = pl.concat(trig).with_columns(t=((pl.col("clock_s") + 29) // 30) * 30)
    hit = events.join(base, on=["game_id", "team_id", "t"]).unique(
        ["game_id", "team_id", "t", "trigger"]
    )
    lab = labels.with_columns(dwp=pl.Series(delta))
    if wp is not None:
        lab = lab.with_columns(win_after=pl.Series(wp + delta))
    return hit.join(lab, on="row")


def trigger_tables(rows: pl.DataFrame) -> pl.DataFrame:
    """Per trigger: n, mean dWP, the share of each next action, the win chance 3 minutes later
    in the games where that action followed (with its n), and when the trigger happens
    (quartiles of the clock, seconds). D-149 added the last two for the decision trees."""
    has_win = "win_after" in rows.columns
    per_action = []
    for a in ACTIONS:
        per_action.append(pl.col(a).sum().alias(f"n_{a}"))
        if has_win:
            per_action.append(pl.col("win_after").filter(pl.col(a) == 1).mean().alias(f"win_{a}"))
    return (
        rows.group_by("trigger")
        .agg(
            pl.len().alias("n"),
            pl.col("dwp").mean().alias("dwp_mean"),
            *(pl.col(a).mean().alias(f"share_{a}") for a in ACTIONS),
            *per_action,
            pl.col("clock_s").quantile(0.25).alias("t_p25"),
            pl.col("clock_s").median().alias("t_med"),
            pl.col("clock_s").quantile(0.75).alias("t_p75"),
        )
        .with_columns(low_data=pl.col("n") < MIN_N)
        .sort("trigger")
    )


def trigger_team_tables(rows: pl.DataFrame) -> pl.DataFrame:
    """Per trigger and team: n and the share of each next action, so a card can show how often
    this opponent did each follow-up next to all pros (D-149)."""
    return (
        rows.group_by("trigger", "team_id")
        .agg(pl.len().alias("n"), *(pl.col(a).mean().alias(f"share_{a}") for a in ACTIONS))
        .sort("trigger", "team_id")
    )
