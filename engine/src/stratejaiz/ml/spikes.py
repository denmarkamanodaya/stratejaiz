"""Power-spike WP bumps from M1 (P5 task 8). Pure.

For each player's spike (level 6, first and second completed item) the bump is the team's M1
change from the last frame at least 60 s before the spike to the first frame at least 90 s
after it, averaged per champion x role x spike. It is an association, shown with n.
"""

from __future__ import annotations

import numpy as np
import polars as pl

BEFORE_S = 60
AFTER_S = 90
STEP_S = 30


def spike_bumps(spike_events: pl.DataFrame, states: pl.DataFrame, wp: np.ndarray) -> pl.DataFrame:
    """`spike_events`: game_id, team_id, champion, role, spike, clock_s. Returns bumps with n."""
    frame = states.select("game_id", "team_id", "t").with_columns(wp=pl.Series(wp))
    ev = spike_events.with_columns(
        t_before=((pl.col("clock_s") - BEFORE_S) // STEP_S) * STEP_S,
        t_after=((pl.col("clock_s") + AFTER_S + STEP_S - 1) // STEP_S) * STEP_S,
    )
    before = frame.rename({"t": "t_before", "wp": "wp_before"})
    after = frame.rename({"t": "t_after", "wp": "wp_after"})
    joined = ev.join(before, on=["game_id", "team_id", "t_before"]).join(
        after, on=["game_id", "team_id", "t_after"]
    )
    return (
        joined.with_columns(bump=pl.col("wp_after") - pl.col("wp_before"))
        .group_by("champion", "role", "spike")
        .agg(
            pl.len().alias("n"),
            pl.col("bump").mean().alias("wp_bump"),
            pl.col("bump").std().alias("sd"),
        )
        .with_columns(low_data=pl.col("n") < 10)
        .sort("champion", "role", "spike")
    )
