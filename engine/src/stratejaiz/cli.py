"""Command-line entry point and composition root: `stratejaiz build|train|eval|serve|demo`.

`build` runs the bronze layer (P1); silver and gold join it in P2-P4. Other commands are stubs
until their phase (STATUS.md).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import polars as pl

from stratejaiz.config import Config, load_config
from stratejaiz.ingest.build import build_bronze
from stratejaiz.ingest.reconcile import reconcile
from stratejaiz.ml.eval_planner import write_planner_report
from stratejaiz.ml.report import write_eval_report
from stratejaiz.ml.train import train_all
from stratejaiz.model.build import build_silver
from stratejaiz.sources.local_feed import LocalFeedSource
from stratejaiz.static.build import build_static
from stratejaiz.static.ddragon import DDragon
from stratejaiz.stats.build import build_gold

COMMANDS: dict[str, str] = {
    "build": "data repo -> bronze (P1) -> silver (P2) + Data Dragon (P3) -> gold (P4)",
    "train": "var/gold -> var/models (P5)",
    "eval": "metrics -> docs/eval/ (P10)",
    "serve": "FastAPI on :8000 (P7)",
    "demo": "build -> train -> serve (P7)",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stratejaiz", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMANDS.items():
        cmd = sub.add_parser(name, help=help_text)
        if name == "build":
            cmd.add_argument("--workers", type=int, default=4, help="worker processes (default 4)")
            cmd.add_argument("--limit", type=int, default=None, help="first N series only")
    return parser


def _ensure_var(config: Config) -> None:
    """Create the git-ignored output directory. Derived data only ever goes here."""
    config.var_dir.mkdir(parents=True, exist_ok=True)


def _build(config: Config, workers: int, limit: int | None) -> int:
    index = config.data_dir / "lol" / "series.csv"
    if not index.exists():
        print(f"stratejaiz build: no data at {config.data_dir} (set STL_DATA_DIR)", file=sys.stderr)
        return 1
    series = LocalFeedSource(config.data_dir).list_series()[:limit]
    start = time.monotonic()
    result = build_bronze(
        series, config.var_dir, workers, lambda d, n: print(f"  bronze {d}/{n}", flush=True)
    )
    bronze = config.var_dir / "bronze"
    final_box = pl.read_parquet(bronze / "final_box" / "*.parquet")
    meta_games = pl.read_csv(config.data_dir / "meta" / "games.csv", infer_schema=False)
    if limit is not None:
        meta_games = meta_games.filter(pl.col("series_id").is_in([s.series_id for s in series]))
    summary = reconcile(final_box, meta_games, result.reports)
    (bronze / "report.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(
        f"bronze: {result.built} built, {result.skipped} unchanged in "
        f"{time.monotonic() - start:.1f}s; games {summary['bronze_games']} "
        f"(meta {summary['meta_finished_games']}); K/D/A mismatches "
        f"{summary['kda_mismatch_count']}/{summary['kda_players_checked'] * 3}; "
        f"winner mismatches {len(summary['winner_mismatches_vs_meta'])}; "
        f"report {bronze / 'report.json'}"
    )
    if limit is not None:
        return 0  # silver needs the whole corpus (role priors, Fearless series)
    start = time.monotonic()
    report = build_silver(config.var_dir, meta_games)
    share = report["role_share"]
    print(
        f"silver: {'unchanged' if report['skipped'] else 'built'} in "
        f"{time.monotonic() - start:.1f}s; main-role share {share['pooled_share']:.2%} "
        f"({share['players_below_95']} of {share['players']} players below 95%); "
        f"team-games without 5 roles {report['team_games_without_5_distinct_roles']}; "
        f"Fearless repeats {len(report['fearless']['games_with_locked_repeat'])}; "
        f"report {config.var_dir / 'silver' / 'report.json'}"
    )
    return _static(config)


def _static(config: Config) -> int:
    start = time.monotonic()
    try:
        report = build_static(config.var_dir, DDragon(config.var_dir / "ddragon"))
    except OSError as exc:
        print(f"static: Data Dragon unreachable and not cached ({exc}); run once online",
              file=sys.stderr)  # fmt: skip
        return 1
    print(
        f"static: {report['patches']} patches in {time.monotonic() - start:.1f}s; "
        f"unmatched items {len(report['unmatched_items'])}, champions "
        f"{len(report['unmatched_champions'])}; icons {report['icons']} "
        f"({report['icon_version']}); report {config.var_dir / 'static' / 'report.json'}"
    )
    if report["unmatched_items"] or report["unmatched_champions"]:
        return 1
    return _gold(config)


def _gold(config: Config) -> int:
    report = build_gold(config.var_dir)
    checks = report["spot_checks"]
    failed = [name for name, check in checks.items() if not check["ok"]]
    verdict = "ok" if not failed else "FAILED: " + ", ".join(failed)
    print(
        f"gold: {len(report['tables'])} tables in {report['seconds']}s (ref patch "
        f"{report['ref_patch']}); spawn spot checks {verdict}; "
        f"report {config.var_dir / 'gold' / 'report.json'}"
    )
    return 0 if not failed else 1


def _train(config: Config) -> int:
    if not (config.var_dir / "silver" / "games.parquet").exists():
        print("stratejaiz train: run `stratejaiz build` first", file=sys.stderr)
        return 1
    r = train_all(config.var_dir)
    print(
        f"train: {r['seconds']}s; M1 holdout log loss {r['m1']['holdout']['log_loss']} vs baseline "
        f"{r['m1']['baseline_holdout']['log_loss']} ({r['m1']['improvement_vs_baseline']:+.1%}); "
        f"M2 winner {r['m2']['winner']}; M5 served {r['m5']['served']}; "
        f"M7 served {r['m7']['served']}; "
        f"M3 query {r['m3']['query_ms']} ms; metrics {config.var_dir / 'models' / 'metrics.json'}"
    )
    return 0


def _eval(config: Config) -> int:
    metrics_path = config.var_dir / "models" / "metrics.json"
    if not metrics_path.exists():
        print("stratejaiz eval: run `stratejaiz train` first", file=sys.stderr)
        return 1
    path = write_eval_report(metrics_path, Path("docs") / "eval")
    planner = write_planner_report(config.var_dir, Path("docs") / "eval")
    print(f"eval: wrote {path} and {planner}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, build config once, and run one command. Returns the exit code."""
    args = _parser().parse_args(argv)
    config = load_config()
    _ensure_var(config)
    if args.command == "build":
        return _build(config, args.workers, args.limit)
    if args.command == "train":
        return _train(config)
    if args.command == "eval":
        return _eval(config)
    print(f"stratejaiz {args.command}: not implemented yet ({COMMANDS[args.command]})")
    return 2


if __name__ == "__main__":
    sys.exit(main())
