"""`stratejaiz package`: the hosted-demo bundle (P7, D-42, D-48). IO edge.

The bundle holds the app source, the lockfile, the built SPA, and only aggregate artefacts: gold
tables, models and Data Dragon static tables. It never holds bronze, silver, the data repo or
any feed. A guard refuses to finish if a forbidden path slips in. The image runs on AWS Lambda
through the AWS Lambda Web Adapter (no new Python dependency); deploying it is an owner step.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import polars as pl

ADAPTER_IMAGE = "public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0"  # released 2026-09-18
PYTHON_IMAGE = "python:3.14-slim"
UV_IMAGE = "ghcr.io/astral-sh/uv:0.11.15"
FORBIDDEN_VAR_DIRS = ("bronze", "silver", "ddragon", "deploy")  # under var/ only
FORBIDDEN_ANYWHERE = ("stl-hackathon-2026-grid-starter",)
FORBIDDEN_SUFFIXES = (".zst", ".jsonl", ".csv")
FORBIDDEN_NAMES = (".env",)
VAR_PARTS = ("gold", "models", "static")

DOCKERFILE = f"""# stratejaiz hosted demo (aggregates only, D-42). Built by `stratejaiz package`.
FROM {ADAPTER_IMAGE} AS adapter
FROM {UV_IMAGE} AS uv
FROM {PYTHON_IMAGE}
COPY --from=adapter /lambda-adapter /opt/extensions/lambda-adapter
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY engine ./engine
RUN uv sync --frozen --no-dev --no-editable
COPY var ./var
COPY web ./web
ENV VAR_DIR=/app/var PORT=8080 OMP_NUM_THREADS=1 AWS_LWA_READINESS_CHECK_PATH=/healthz
CMD ["/app/.venv/bin/stratejaiz", "serve", "--host", "0.0.0.0", "--port", "8080", \\
     "--web", "/app/web/dist"]
"""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit(repo: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        )
    except OSError, subprocess.CalledProcessError:
        return None
    return out.stdout.strip()


def image_dir(var_dir: Path) -> Path | None:
    """Folder of cached icons to serve at /dd: var/images in a bundle, else the newest
    var/ddragon/<version>/img."""
    if (var_dir / "images").is_dir():
        return var_dir / "images"
    versions = sorted(
        (p for p in (var_dir / "ddragon").glob("*/img") if p.is_dir()),
        key=lambda p: tuple(int(x) for x in p.parent.name.split(".") if x.isdigit()),
    )
    return versions[-1] if versions else None


def _only_png(folder: str, names: list[str]) -> list[str]:
    return [n for n in names if not n.endswith(".png") and not (Path(folder) / n).is_dir()]


def _forbidden(bundle: Path, path: Path) -> bool:
    rel = path.relative_to(bundle)
    in_var = rel.parts[:1] == ("var",)
    return (
        (in_var and any(part in FORBIDDEN_VAR_DIRS for part in rel.parts[1:]))
        or any(f in rel.as_posix() for f in FORBIDDEN_ANYWHERE)
        or path.suffix in FORBIDDEN_SUFFIXES
        or path.name in FORBIDDEN_NAMES
    )


def _guard(bundle: Path) -> None:
    bad = [p for p in bundle.rglob("*") if p.is_file() and _forbidden(bundle, p)]
    if bad:
        shutil.rmtree(bundle)
        raise RuntimeError(f"bundle refused: forbidden paths {[str(p) for p in bad[:5]]}")


def scramble_ids(models: Path) -> dict[str, int]:
    """Replace game and series ids in the M3 rows and M4 labels with random opaque ids (D-86).

    The planner uses them only to group rows (follow a game forward, bootstrap by series), so a
    consistent random mapping keeps every feature working. The mapping is never written down,
    so the hosted bundle cannot be traced back to a specific match. Team ids stay: the gold
    tables and the opponent policy (M7) are keyed by them.
    """
    rows = pl.read_parquet(models / "m3_rows.parquet")
    labels = pl.read_parquet(models / "m4_labels.parquet")
    mapping = {}
    for col, prefix in (("game_id", "g"), ("series_id", "s")):
        ids = sorted(
            set(rows[col].to_list())
            | (set(labels[col].to_list()) if col in labels.columns else set())
        )
        order = sorted(range(len(ids)), key=lambda _: secrets.randbits(64))
        mapping[col] = {old: f"{prefix}{order[i]}" for i, old in enumerate(ids)}
    rows = rows.with_columns(pl.col(c).replace_strict(mapping[c]) for c in ("game_id", "series_id"))
    labels = labels.with_columns(pl.col("series_id").replace_strict(mapping["series_id"]))
    rows.write_parquet(models / "m3_rows.parquet", compression="zstd")
    labels.write_parquet(models / "m4_labels.parquet", compression="zstd")
    return {col: len(m) for col, m in mapping.items()}


def build_bundle(var_dir: Path, repo: Path, web_dist: Path | None) -> Path:
    """Assemble var/deploy/bundle with a Dockerfile and a manifest. Returns its path."""
    bundle = var_dir / "deploy" / "bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    (bundle / "var").mkdir(parents=True)
    for name in ("pyproject.toml", "uv.lock", "README.md", "LICENSE"):
        shutil.copy2(repo / name, bundle / name)
    shutil.copytree(
        repo / "engine" / "src",
        bundle / "engine" / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    for part in VAR_PARTS:
        src = var_dir / part
        shutil.copytree(
            src, bundle / "var" / part, ignore=shutil.ignore_patterns("*.tmp", "report.json")
        )
    # Data Dragon icons + minimap only (Riot assets, D-44): PNGs of the newest version, copied to
    # var/images so raw Data Dragon JSON never enters the bundle.
    images = image_dir(var_dir)
    if images:
        shutil.copytree(images, bundle / "var" / "images", ignore=_only_png)
    web = bundle / "web" / "dist"
    if web_dist:
        shutil.copytree(web_dist, web)
    else:
        web.mkdir(parents=True)
    scrambled = scramble_ids(bundle / "var" / "models")
    (bundle / "Dockerfile").write_text(DOCKERFILE, encoding="utf-8")
    _guard(bundle)
    files = sorted(p for p in bundle.rglob("*") if p.is_file())
    manifest = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": _git_commit(repo),
        "contents": "app source, lockfile, SPA, gold tables, models, Data Dragon static tables "
        "and icons",
        "scrambled_ids": scrambled,
        "excluded": {
            "var_dirs": list(FORBIDDEN_VAR_DIRS),
            "suffixes": list(FORBIDDEN_SUFFIXES),
            "names": list(FORBIDDEN_NAMES),
        },
        "files": [
            {
                "path": p.relative_to(bundle).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": _sha256(p),
            }
            for p in files
        ],
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return bundle
