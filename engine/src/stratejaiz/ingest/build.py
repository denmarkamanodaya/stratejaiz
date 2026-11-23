"""Bronze build: every LoL feed -> one Parquet file per table per series (P1). IO edge.

Resumable through `var/manifest.json`: a series is skipped when its feed's size and mtime, and the
hash of the code that shapes bronze rows, match the manifest and all its Parquet files exist.
Four worker processes keep the Mac cool.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from stratejaiz.ingest import schema, transform
from stratejaiz.ingest.schema import TABLES
from stratejaiz.ingest.transform import BronzeSeries, transform_series
from stratejaiz.model import zones
from stratejaiz.sources.base import SeriesRef
from stratejaiz.sources.local_feed import iter_feed_file

MANIFEST_LAYER = "bronze"


def code_version() -> str:
    """Short hash of the modules that decide bronze rows; a change forces a rebuild."""
    digest = hashlib.sha256()
    for module in (transform, schema, zones):
        digest.update(Path(module.__file__ or "").read_bytes())
    return digest.hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class BuildResult:
    """Counts for one bronze build run."""

    total: int
    built: int
    skipped: int
    reports: dict[str, dict[str, Any]]


def _fingerprint(path: Path) -> dict[str, int]:
    stat = path.stat()
    return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def _out_path(bronze_dir: Path, table: str, series_id: str) -> Path:
    return bronze_dir / table / f"{series_id}.parquet"


def write_series(bronze: BronzeSeries, bronze_dir: Path) -> dict[str, int]:
    """Write one series' tables atomically (tmp file + rename). Returns row counts."""
    counts = {}
    for table, columns in TABLES.items():
        frame = pl.DataFrame(getattr(bronze, table), schema=columns, orient="row")
        path = _out_path(bronze_dir, table, bronze.series_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".parquet.tmp")
        frame.write_parquet(tmp, compression="zstd")
        os.replace(tmp, path)
        counts[table] = frame.height
    return counts


def ingest_one(series_id: str, feed: Path, bronze_dir: Path) -> tuple[str, dict[str, Any]]:
    """Worker: read one feed, transform, write. Returns the manifest entry."""
    bronze = transform_series(series_id, iter_feed_file(feed))
    counts = write_series(bronze, bronze_dir)
    entry = {**_fingerprint(feed), "code": code_version(), "rows": counts}
    return series_id, {**entry, "report": bronze.report}


def _load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_manifest(path: Path, manifest: dict[str, Any]) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _is_current(entry: dict[str, Any] | None, ref: SeriesRef, bronze_dir: Path) -> bool:
    if not entry or {k: entry.get(k) for k in ("size", "mtime_ns")} != _fingerprint(ref.file):
        return False
    if entry.get("code") != code_version():
        return False
    return all(_out_path(bronze_dir, t, ref.series_id).exists() for t in TABLES)


def build_bronze(
    series: list[SeriesRef],
    var_dir: Path,
    workers: int = 4,
    progress: Callable[[int, int], None] | None = None,
) -> BuildResult:
    """Ingest every series that changed since the last run. Saves the manifest as it goes."""
    bronze_dir = var_dir / "bronze"
    manifest_path = var_dir / "manifest.json"
    manifest = _load_manifest(manifest_path)
    layer: dict[str, Any] = manifest.setdefault(MANIFEST_LAYER, {})
    known = {ref.series_id for ref in series}
    for stale in set(layer) - known:
        del layer[stale]
    todo = [ref for ref in series if not _is_current(layer.get(ref.series_id), ref, bronze_dir)]

    done = 0
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(ingest_one, r.series_id, r.file, bronze_dir) for r in todo]
            for future in as_completed(futures):
                series_id, entry = future.result()
                layer[series_id] = entry
                done += 1
                if done % 25 == 0 or done == len(todo):
                    _save_manifest(manifest_path, manifest)
                    if progress:
                        progress(done, len(todo))
    _save_manifest(manifest_path, manifest)
    reports = {sid: entry["report"] for sid, entry in layer.items()}
    return BuildResult(len(series), len(todo), len(series) - len(todo), reports)
