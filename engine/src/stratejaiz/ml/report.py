"""`stratejaiz eval`: turn var/models/metrics.json into docs/eval/<date>-models.md (P5 task 10).

The report is committed, so it holds aggregate metrics only: no rows, teams, players or games.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _rel_table(rows: list[dict[str, Any]]) -> list[str]:
    out = ["| Bin | Mean predicted | Observed | n |", "|---|---|---|---|"]
    out += [
        f"| {r['bin']} | {r['mean_pred']:.3f} | {r['observed']:.3f} | {r['n']:,} |" for r in rows
    ]
    return out


def _metric_row(name: str, r: dict[str, Any]) -> str:
    return f"| {name} | {r['log_loss']} | {r['brier']} | {r['auc']} | {r['ece']} |"


def render(m: dict[str, Any], date: str) -> str:
    """Markdown for one metrics snapshot."""
    m1, base, m2, m4, m5, m7 = (
        m["m1"],
        m["m1"]["baseline_holdout"],
        m["m2"],
        m["m4"],
        m["m5"],
        m["m7"],
    )
    h = m1["holdout"]
    lines = [
        f"# Model evaluation, {date}",
        "",
        f"Holdout = patches 16.7 and later ({m['holdout_rows']:,} team-frames of "
        f"{m['rows']:,}); every model",
        "is fitted on earlier patches, scored here, then refitted on all games for serving.",
        "Series never straddle the split. Aggregates only. Associations, not causes.",
        "",
        "## M1 win probability",
        "",
        "| Model | Log loss | Brier | AUC | ECE |",
        "|---|---|---|---|---|",
        _metric_row("M1 (monotonic boosted trees + isotonic)", h),
        _metric_row("Baseline (logistic, gold diff x clock)", base),
        "",
        f"M1 is {m1['improvement_vs_baseline']:.1%} better on log loss; the plan's target was "
        f"{m1['target_improvement']:.0%} (missed, D-76). M1 is served because it beats the "
        "baseline. "
        f"Inference: {m1['latency_ms']} ms per row.",
        "",
        "Reliability (holdout):",
        "",
        *_rel_table(h["reliability"]),
        "",
        "Log loss by 5-minute bucket: "
        + ", ".join(f"{b['from_s'] // 60}m {b['log_loss']}" for b in h.get("by_5min", [])),
        "",
        "## M2 lane matchup",
        "",
        "| Predictor | Holdout log loss |",
        "|---|---|",
        f"| M2 (L2 logistic: champion x role + matchup terms + side) | {m2['log_loss_m2']} |",
        f"| P4 shrunk table | {m2['log_loss_p4_table']} |",
        f"| Side only (blue win rate) | {m2['log_loss_side_only']} |",
        "",
        f"Winner: **{m2['winner']}** (D-77) on {m2['holdout_lanes']:,} holdout lanes. "
        f"GD15 RMSE: M2 {m2['gd15_rmse_m2']}, table {m2['gd15_rmse_p4_table']}. "
        "Champion matchup signal in pro play is weak; counters are shown with intervals and n. "
        f"Inference: {m2['latency_ms']} ms.",
        "",
        "## M3 state index",
        "",
        f"{m['m3']['rows']:,} states; one query (k = 50, clock +/- 60 s) takes "
        f"{m['m3']['query_ms']} ms.",
        "",
        "## M4 action values",
        "",
        f"- Taking Baron has positive dWP in {m4['baron_positive_share']:.0%} of "
        f"{m4['baron_states']} late sampled states where it applies (target > 90%).",
        f"- Quiet 3 minutes (neither team acts): mean dWP {m4['quiet_dwp_mean']:+.4f} "
        f"(near 0). Our own reset/farm: {m4['reset_farm_dwp_mean']:+.4f}, because the enemy "
        "acts in those windows (D-78).",
        "",
        "| Trigger | n | Mean dWP |",
        "|---|---|---|",
        *[f"| {t['trigger']} | {t['n']:,} | {t['dwp_mean']:+.4f} |" for t in m4["triggers"]],
        "",
        "## M5 comp-aware win probability",
        "",
        f"Holdout log loss: M5 {m5['holdout_log_loss_m5']} vs M1 {m5['holdout_log_loss_m1']}. "
        f"Served as the planner's evaluation: **{m5['served']}** (D-79). L2 chosen on validation: "
        f"{m5['fit']['l2']}.",
        "",
        "## M7 policy",
        "",
        f"Holdout log loss: team-aware {m7['holdout_log_loss_team']} vs league-wide "
        f"{m7['holdout_log_loss_league']}. Served: **{m7['served']}** (D-80); team scale "
        f"{m7['team_scale']}; one-vs-rest ECE {m7['ece_one_vs_rest']}.",
        "",
        "## Power-spike WP bumps",
        "",
        "Median bump per spike: "
        + ", ".join(f"{k} {v:+.4f}" for k, v in sorted(m["spikes"]["median_bump"].items())),
        "",
        f"Training took {m['seconds']} s.",
        "",
    ]
    return "\n".join(lines)


def write_eval_report(metrics_path: Path, out_dir: Path) -> Path:
    """Write docs/eval/<date>-models.md from metrics.json and return its path."""
    date = time.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{date}-models.md"
    path.write_text(
        render(json.loads(metrics_path.read_text(encoding="utf-8")), date), encoding="utf-8"
    )
    return path
