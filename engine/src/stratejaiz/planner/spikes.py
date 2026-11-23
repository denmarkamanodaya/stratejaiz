"""Power-spike windows for both comps on one clock (P6 task 6). Pure.

A champion's spike counts from its pro median clock (level 6, first and second completed item).
Minutes where we have reached more spikes than they have are fight windows; the reverse are
danger windows. Each spike's M1 bump (P5) is listed as context. Not an order.
"""

from __future__ import annotations

from typing import Any

import polars as pl

TIMELINE_MIN = 35


def _weights(
    comp: list[tuple[str, str]], spikes: pl.DataFrame, bumps: pl.DataFrame
) -> pl.DataFrame:
    keys = pl.DataFrame({"champion": [c for c, _ in comp], "role": [r for _, r in comp]})
    s = spikes.join(keys, on=["champion", "role"]).select("champion", "role", "spike", "p50")
    b = bumps.select("champion", "role", "spike", "wp_bump")
    return s.join(b, on=["champion", "role", "spike"], how="left").with_columns(w=pl.lit(1.0))


def spike_windows(
    ours: list[tuple[str, str]],
    theirs: list[tuple[str, str]],
    spikes: pl.DataFrame,
    bumps: pl.DataFrame,
) -> dict[str, Any]:
    """Per-minute spike totals for both teams and the fight/danger windows."""
    wo, wt = _weights(ours, spikes, bumps), _weights(theirs, spikes, bumps)
    curve = []
    for minute in range(TIMELINE_MIN + 1):
        t = minute * 60
        us = float(wo.filter(pl.col("p50") <= t)["w"].sum())
        them = float(wt.filter(pl.col("p50") <= t)["w"].sum())
        curve.append({"minute": minute, "ours": round(us, 4), "theirs": round(them, 4)})
    windows, current = [], None
    for point in curve:
        side = (
            "fight"
            if point["ours"] > point["theirs"]
            else "danger"
            if point["theirs"] > point["ours"]
            else None
        )
        if current and current["kind"] == side:
            current["to"] = point["minute"]
        else:
            if current:
                windows.append(current)
            current = (
                {"kind": side, "from": point["minute"], "to": point["minute"]} if side else None
            )
    if current:
        windows.append(current)
    spikes_list = [
        {"team": team, **r}
        for team, w in (("ours", wo), ("theirs", wt))
        for r in w.sort("p50").to_dicts()
    ]
    return {"curve": curve, "windows": windows, "spikes": spikes_list}
