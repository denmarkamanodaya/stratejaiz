"""`stratejaiz package`: the hosted-demo bundle (P7, D-42, D-48). IO edge.

The bundle holds the app source, the lockfile, the built SPA, and only aggregate artefacts: gold
tables, models and Data Dragon static tables. It never holds bronze, silver, the data repo or
any feed. A guard refuses to finish if a forbidden path slips in. The image runs on AWS Lambda
through the AWS Lambda Web Adapter (no new Python dependency); deploying it is an owner step.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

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
    web = bundle / "web" / "dist"
    if web_dist:
        shutil.copytree(web_dist, web)
    else:
        web.mkdir(parents=True)
    (bundle / "Dockerfile").write_text(DOCKERFILE, encoding="utf-8")
    _guard(bundle)
    files = sorted(p for p in bundle.rglob("*") if p.is_file())
    manifest = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": _git_commit(repo),
        "contents": "app source, lockfile, SPA, gold tables, models, Data Dragon static tables",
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
