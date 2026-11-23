"""Runtime configuration, read from the environment once (docs/02-architecture.md, "Config").

Only `cli.py` (the composition root) calls `load_config()`. Pure layers (`advise/`, `stats/`,
`model/`, the `ml/` core) never read env; they receive values as arguments.

Secrets live in `.env` (git-ignored). Load it with `uv run --env-file .env ...`.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATA_DIR = "../stl-hackathon-2026-grid-starter"
DEFAULT_VAR_DIR = "./var"


@dataclass(frozen=True, slots=True)
class Config:
    """Validated settings for one process."""

    data_dir: Path
    var_dir: Path
    anthropic_api_key: str | None
    narrate_enabled: bool
    demo_auth: bool = False
    demo_password_hash: str | None = None
    session_secret: str | None = None


def _parse_bool(name: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{name} must be true or false, got {raw!r}")


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Build a `Config` from `env` (defaults to `os.environ`).

    Raises `ValueError` on a malformed value, so a bad setting stops the process at start.
    """
    source = os.environ if env is None else env
    key = source.get("ANTHROPIC_API_KEY", "").strip() or None
    demo_auth = _parse_bool("DEMO_AUTH", source.get("DEMO_AUTH", "off"))
    password_hash = source.get("DEMO_PASSWORD_HASH", "").strip() or None
    session_secret = source.get("SESSION_SECRET", "").strip() or None
    if demo_auth and not (password_hash and session_secret):
        raise ValueError("DEMO_AUTH=on needs DEMO_PASSWORD_HASH and SESSION_SECRET")
    return Config(
        data_dir=Path(source.get("STL_DATA_DIR", DEFAULT_DATA_DIR)).expanduser(),
        var_dir=Path(source.get("VAR_DIR", DEFAULT_VAR_DIR)).expanduser(),
        anthropic_api_key=key,
        narrate_enabled=_parse_bool("NARRATE_ENABLED", source.get("NARRATE_ENABLED", "false")),
        demo_auth=demo_auth,
        demo_password_hash=password_hash,
        session_secret=session_secret,
    )
