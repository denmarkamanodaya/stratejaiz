"""Planner backtest and sanity checks (P6 task 8 and exit criteria). Writes
docs/eval/<date>-planner.md with aggregates only.

Backtest: on held-out games (series with a game on 16.7+), compare the 9-minute WP change of
teams whose actual next 3 minutes matched the planner's first move against those that did
otherwise, from the same sampled states. The served models were refitted on all games, so this
is an in-sample sanity signal, not proof of effect.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from stratejaiz.ml.actions import ACTIONS, HORIZON_S
from stratejaiz.ml.features import FEATURE_NAMES, HOLDOUT_FROM_PATCH
from stratejaiz.planner.engine import Engine, load_engine
from stratejaiz.planner.search import plan
from stratejaiz.stats.core import patch_ordinal

SAMPLE = 300
CLOCKS = (600, 900, 1200, 1500)
LEAD_GOLD = 4000
STRONG_TEAMS = 5
BOOTSTRAP = 200
SEED = 20261123
_T = FEATURE_NAMES.index("t")
_G = FEATURE_NAMES.index("gold_diff")


def _rows_at(engine: Engine, mask: np.ndarray, rng: np.random.Generator, size: int) -> np.ndarray:
    on_clock = np.isin(np.round(engine.x[:, _T]), CLOCKS)
    cand = np.where(mask & on_clock & (engine.enemy_row >= 0))[0]
    return rng.choice(cand, size=min(size, len(cand)), replace=False)


def _nine_minute_delta(engine: Engine, row: int) -> float:
    cur = row
    for _ in range(3):
        nxt = engine.next_row[cur]
        if nxt < 0:
            return float(engine.wp_next[cur] - engine.wp[row])
        cur = nxt
    return float(engine.wp[cur] - engine.wp[row])


def _plan_first(engine: Engine, row: int, uniform: bool = False) -> tuple[str | None, Any]:
    state = engine.x[row].copy()
    state[_T] = round(state[_T])
    p = plan(
        engine,
        state,
        str(engine.team[engine.enemy_row[row]]),
        uniform_replies=uniform,
        with_branches=False,
    )
    return (p.principal.steps[0].action if p.principal.steps else None), p


def _holdout_mask(engine: Engine, var_dir: Path) -> np.ndarray:
    games = pl.read_parquet(var_dir / "silver" / "games.parquet").select(
        "game_id", "series_id", "patch"
    )
    rows = pl.read_parquet(var_dir / "models" / "m3_rows.parquet").select("game_id")
    cut = pl.DataFrame({"p": [HOLDOUT_FROM_PATCH]}).select(patch_ordinal(pl.col("p"))).item()
    newest = (
        games.with_columns(o=patch_ordinal(pl.col("patch")))
        .group_by("series_id")
        .agg((pl.col("o").max() >= cut).alias("ho"))
    )
    flag = games.join(newest, on="series_id").select("game_id", "ho")
    return rows.join(flag, on="game_id", how="left")["ho"].fill_null(False).to_numpy()


def run(var_dir: Path) -> dict[str, Any]:
    """Backtest + sanity checks over sampled states. Returns aggregates for the report."""
    engine = load_engine(var_dir)
    rng = np.random.default_rng(SEED)
    holdout = _holdout_mask(engine, var_dir)
    rows = _rows_at(engine, holdout, rng, SAMPLE)
    firsts, deltas, matched, series, timings, baron_early = [], [], [], [], [], 0
    for row in rows:
        start = time.perf_counter()
        first, p = _plan_first(engine, row)
        timings.append((time.perf_counter() - start) * 1000)
        baron_early += sum(
            1 for s in p.principal.steps if s.action == "baron" and s.t + HORIZON_S < 1200
        )
        if first is None:
            continue
        firsts.append(first)
        deltas.append(_nine_minute_delta(engine, row))
        matched.append(bool(engine.own[row, ACTIONS.index(first)]))
        series.append(engine.series[row])
    d, m, s = np.array(deltas), np.array(matched), np.array(series)
    gap = float(d[m].mean() - d[~m].mean()) if m.any() and (~m).any() else None
    uniq = np.unique(s)
    boots = []
    for _ in range(BOOTSTRAP):
        pick = rng.choice(uniq, len(uniq))
        idx = np.concatenate([np.where(s == u)[0] for u in pick])
        if m[idx].any() and (~m[idx]).any():
            boots.append(d[idx][m[idx]].mean() - d[idx][~m[idx]].mean())
    lead_rows = _rows_at(
        engine, (engine.x[:, _G] >= LEAD_GOLD) & (engine.x[:, _T] >= 900), rng, 100
    )
    lead_first = [_plan_first(engine, r)[0] for r in lead_rows]
    strong = _strong_teams(engine)
    habit_rows = _rows_at(
        engine, np.isin(engine.team[np.maximum(engine.enemy_row, 0)], strong), rng, 100
    )
    changed = [
        _plan_first(engine, r)[0] != _plan_first(engine, r, uniform=True)[0] for r in habit_rows
    ]
    any_rows = _rows_at(engine, np.ones(len(engine.x), dtype=bool), rng, 100)
    changed_any = [
        _plan_first(engine, r)[0] != _plan_first(engine, r, uniform=True)[0] for r in any_rows
    ]
    return {
        "states": len(rows),
        "planned": len(firsts),
        "latency_ms_mean": round(float(np.mean(timings)), 1),
        "latency_ms_p95": round(float(np.percentile(timings, 95)), 1),
        "first_moves": {a: firsts.count(a) for a in sorted(set(firsts))},
        "matched": int(m.sum()),
        "unmatched": int((~m).sum()),
        "dwp9_matched": round(float(d[m].mean()), 4) if m.any() else None,
        "dwp9_unmatched": round(float(d[~m].mean()), 4) if (~m).any() else None,
        "gap": round(gap, 4) if gap is not None else None,
        "gap_ci90": [
            round(float(np.quantile(boots, 0.05)), 4),
            round(float(np.quantile(boots, 0.95)), 4),
        ]
        if boots
        else None,
        "baron_before_window": baron_early,
        "lead_states": len(lead_first),
        "lead_prefers_objective_share": round(
            float(np.mean([f not in (None, "reset_farm") for f in lead_first])), 3
        ),
        "habit_states": len(changed),
        "m7_changes_line_share_strong": round(float(np.mean(changed)), 3),
        "m7_changes_line_share_any": round(float(np.mean(changed_any)), 3),
    }


def _strong_teams(engine: Engine) -> list[str]:
    """Teams whose M7 team coefficients deviate most from the league (largest norm)."""
    pol = engine.m7
    if not pol.teams:
        return []
    coef = pol.model.coef_[:, -len(pol.teams) :] * pol.team_scale
    norms = np.linalg.norm(coef, axis=0)
    names = sorted(pol.teams, key=pol.teams.get)
    return [names[i] for i in np.argsort(norms)[::-1][:STRONG_TEAMS]]


def render(r: dict[str, Any], date: str) -> str:
    """Markdown report (aggregates only)."""
    moves = ", ".join(f"{k} {v}" for k, v in r["first_moves"].items())
    ci = r["gap_ci90"]
    return "\n".join(
        [
            f"# Planner evaluation, {date}",
            "",
            "Sampled states at 10, 15, 20 and 25 minutes from held-out series (16.7+). Served",
            "models were refitted on all games, so the backtest is an in-sample sanity signal,",
            "not proof of effect.",
            "",
            "## Speed",
            "",
            f"One plan (depth 3, beam 4): mean {r['latency_ms_mean']} ms, "
            f"p95 {r['latency_ms_p95']} ms (target < 300 ms).",
            "",
            "## Backtest",
            "",
            f"{r['planned']} plans; first moves: {moves}.",
            "",
            "| Group | n | Mean WP change over 9 min |",
            "|---|---|---|",
            f"| Did the planner's first move | {r['matched']} | {r['dwp9_matched']:+.4f} |",
            f"| Did something else | {r['unmatched']} | {r['dwp9_unmatched']:+.4f} |",
            "",
            f"Gap: {r['gap']:+.4f} (90% interval by series {ci[0]:+.4f} to {ci[1]:+.4f}).",
            "Teams that took the suggested objective are teams that succeeded at it, so the gap",
            "includes success bias.",
            "",
            "## Sanity checks",
            "",
            f"- Baron proposed before its observed window: {r['baron_before_window']} times "
            "(must be 0).",
            f"- With a gold lead of 4,000+ after 15:00, the first move is an objective in "
            f"{r['lead_prefers_objective_share']:.0%} of {r['lead_states']} states.",
            "- Uniform replies instead of M7 change the first move in "
            f"{r['m7_changes_line_share_strong']:.0%} "
            f"of {r['habit_states']} states vs the 5 strongest-habit opponents "
            f"({r['m7_changes_line_share_any']:.0%} vs any opponent).",
            "",
        ]
    )


def write_planner_report(var_dir: Path, out_dir: Path) -> Path:
    """Run the backtest and write docs/eval/<date>-planner.md."""
    date = time.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{date}-planner.md"
    path.write_text(render(run(var_dir), date), encoding="utf-8")
    return path
