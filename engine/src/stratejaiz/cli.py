"""Command-line entry point and composition root.

`stratejaiz build|train|eval|serve|demo|package|hash-password`. Heavy modules are imported inside
each command, so `serve` can pin OpenMP to one thread before scikit-learn loads (D-81) while
`train` keeps every core.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from stratejaiz.config import Config, load_config

COMMANDS: dict[str, str] = {
    "build": "data repo -> bronze (P1) -> silver (P2) + Data Dragon (P3) -> gold (P4)",
    "train": "var/gold -> var/models (P5)",
    "eval": "metrics + planner backtest -> docs/eval/",
    "serve": "FastAPI on :8000 (P7)",
    "demo": "build -> train (when inputs changed) -> serve",
    "package": "deploy bundle (gold + models + app, no raw data) -> var/deploy/",
    "hash-password": "print a DEMO_PASSWORD_HASH for the hosted demo (password from stdin)",
    "openapi": "write the API schema (no data needed) for the web client's generated types",
    "e2e": "end-to-end HTTP checks: --spawn (local server, auth on) or --base URL (running server)",
}
DEFAULT_WEB = Path("web") / "dist"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stratejaiz", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMANDS.items():
        cmd = sub.add_parser(name, help=help_text)
        if name in {"build", "demo"}:
            cmd.add_argument("--workers", type=int, default=4, help="worker processes (default 4)")
        if name == "build":
            cmd.add_argument("--limit", type=int, default=None, help="first N series only")
        if name in {"serve", "demo"}:
            cmd.add_argument("--host", default="127.0.0.1")
            cmd.add_argument("--port", type=int, default=8000)
            cmd.add_argument(
                "--web", type=Path, default=DEFAULT_WEB, help="built SPA to serve at /"
            )
        if name == "package":
            cmd.add_argument("--web", type=Path, default=DEFAULT_WEB)
        if name == "openapi":
            cmd.add_argument("--out", type=Path, default=Path("web") / "openapi.json")
        if name == "e2e":
            target = cmd.add_mutually_exclusive_group(required=True)
            target.add_argument(
                "--spawn", action="store_true", help="start a local server with auth on"
            )
            target.add_argument("--base", help="URL of a running server (password in E2E_PASSWORD)")
    return parser


def _ensure_var(config: Config) -> None:
    """Create the git-ignored output directory. Derived data only ever goes here."""
    config.var_dir.mkdir(parents=True, exist_ok=True)


def _build(config: Config, workers: int, limit: int | None) -> int:
    import polars as pl

    from stratejaiz.ingest.build import build_bronze
    from stratejaiz.ingest.reconcile import reconcile
    from stratejaiz.model.build import build_silver
    from stratejaiz.sources.local_feed import LocalFeedSource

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
    from stratejaiz.static.build import build_static
    from stratejaiz.static.ddragon import DDragon

    start = time.monotonic()
    try:
        report = build_static(config.var_dir, DDragon(config.var_dir / "ddragon"))
    except OSError as exc:
        print(
            f"static: Data Dragon unreachable and not cached ({exc}); run once online",
            file=sys.stderr,
        )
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
    from stratejaiz.stats.build import build_gold

    report = build_gold(config.var_dir)
    failed = [name for name, check in report["spot_checks"].items() if not check["ok"]]
    verdict = "ok" if not failed else "FAILED: " + ", ".join(failed)
    print(
        f"gold: {len(report['tables'])} tables in {report['seconds']}s (ref patch "
        f"{report['ref_patch']}); spawn spot checks {verdict}; "
        f"report {config.var_dir / 'gold' / 'report.json'}"
    )
    return 0 if not failed else 1


def _train(config: Config) -> int:
    from stratejaiz.ml.train import train_all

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
    os.environ.setdefault("OMP_NUM_THREADS", "1")  # benchmarks measure serving conditions (D-81)
    from stratejaiz.ml.eval_planner import write_planner_report
    from stratejaiz.ml.report import write_eval_report

    metrics_path = config.var_dir / "models" / "metrics.json"
    if not metrics_path.exists():
        print("stratejaiz eval: run `stratejaiz train` first", file=sys.stderr)
        return 1
    from stratejaiz.api.bench import write_api_report

    path = write_eval_report(metrics_path, Path("docs") / "eval")
    planner = write_planner_report(config.var_dir, Path("docs") / "eval")
    api = write_api_report(config.var_dir, Path("docs") / "eval")
    print(f"eval: wrote {path}, {planner} and {api}")
    return 0


def _serve(config: Config, host: str, port: int, web: Path) -> int:
    os.environ.setdefault("OMP_NUM_THREADS", "1")  # D-81: one-row predictions, before sklearn loads
    import uvicorn

    from stratejaiz.advise.context import load_context
    from stratejaiz.api.app import create_app

    if not (config.var_dir / "models" / "metrics.json").exists():
        print(
            "stratejaiz serve: run `stratejaiz build` and `stratejaiz train` first", file=sys.stderr
        )
        return 1
    from stratejaiz.deploy import image_dir

    ctx = load_context(config.var_dir)
    app = create_app(ctx, config, web if web.exists() else None, image_dir(config.var_dir))
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


def _models_current(config: Config) -> bool:
    metrics = config.var_dir / "models" / "metrics.json"
    gold = config.var_dir / "gold" / "report.json"
    return metrics.exists() and gold.exists() and metrics.stat().st_mtime >= gold.stat().st_mtime


def _demo(config: Config, args: argparse.Namespace) -> int:
    code = _build(config, args.workers, None)
    if code:
        return code
    if not _models_current(config):
        code = _train(config)
        if code:
            return code
    return _serve(config, args.host, args.port, args.web)


def _package(config: Config, web: Path) -> int:
    from stratejaiz.deploy import build_bundle

    out = build_bundle(config.var_dir, Path.cwd(), web if web.exists() else None)
    print(f"package: bundle at {out} (gold + models + static + app; no bronze or silver)")
    return 0


def _hash_password() -> int:
    from stratejaiz.api.auth import hash_password

    password = (
        getpass.getpass("Demo password: ")
        if sys.stdin.isatty()
        else sys.stdin.readline().rstrip("\n")
    )
    if len(password) < 12:
        print("hash-password: use at least 12 characters", file=sys.stderr)
        return 1
    print(hash_password(password))
    return 0


def _openapi(out: Path) -> int:
    from stratejaiz.api.app import create_app

    schema = create_app(None, Config(Path("."), Path("var"), None, False)).openapi()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(schema, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"openapi: wrote {out}")
    return 0


def _e2e(args: argparse.Namespace) -> int:
    from stratejaiz.e2e import check_base, report, spawn_and_check

    checks = spawn_and_check() if args.spawn else check_base(args.base)
    print(report(checks))
    return 0 if checks and all(c.ok for c in checks) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, build config once, and run one command. Returns the exit code."""
    args = _parser().parse_args(argv)
    if args.command == "hash-password":
        return _hash_password()
    if args.command == "e2e":
        return _e2e(args)
    if args.command == "openapi":
        return _openapi(args.out)
    config = load_config()
    _ensure_var(config)
    if args.command == "build":
        return _build(config, args.workers, args.limit)
    if args.command == "train":
        return _train(config)
    if args.command == "eval":
        return _eval(config)
    if args.command == "serve":
        return _serve(config, args.host, args.port, args.web)
    if args.command == "demo":
        return _demo(config, args)
    if args.command == "package":
        return _package(config, args.web)
    print(f"stratejaiz {args.command}: unknown command", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
