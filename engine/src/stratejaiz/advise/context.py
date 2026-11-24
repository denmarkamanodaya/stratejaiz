"""The request-time context: planner engine, M2, every gold table (loaded once at startup).

Only gold tables, models and Data Dragon static data are read, never bronze or silver, so the
hosted demo bundle can hold aggregates only (D-42).
"""

from __future__ import annotations

import copy
import json
import pickle
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl

from stratejaiz.ml.matchup import MatchupModel
from stratejaiz.planner.engine import Engine, load_engine
from stratejaiz.settings import Settings, defaults, load_settings

ROLES = ("top", "jungle", "mid", "bot", "support")
CACHE_MAX = 4096  # entries; the oldest go first (cleared whenever Settings change)


class AdviceError(ValueError):
    """Bad advice input (unknown team, champion or role); the API maps it to 422."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Context:
    """Everything advice functions read. Built once; treated as read-only."""

    engine: Engine
    m2: MatchupModel
    gold: dict[str, pl.DataFrame]
    duo: pl.DataFrame
    triggers: pl.DataFrame
    champions: set[str] = field(default_factory=set)
    team_names: dict[str, str] = field(default_factory=dict)
    cache: dict[Any, Any] = field(default_factory=dict)
    trigger_teams: pl.DataFrame | None = None  # per-team follow-up shares (D-149), optional
    settings: Settings = field(default_factory=defaults)
    var_dir: Path | None = None

    def table(self, name: str) -> pl.DataFrame:
        return self.gold[name]

    def check_champion(self, name: str) -> None:
        if name not in self.champions:
            raise AdviceError("UNKNOWN_CHAMPION", f"unknown champion: {name}")

    def check_team(self, team_id: str) -> None:
        if team_id not in self.team_names:
            raise AdviceError("UNKNOWN_TEAM", f"unknown team id: {team_id}")


def cache_key(*parts: Any) -> str:
    """A stable cache key for plain JSON-like arguments (picks, sequences, settings-free inputs)."""
    return json.dumps(parts, sort_keys=True, default=str, separators=(",", ":"))


def memo[T](ctx: Any, key: str, build: Callable[[], T]) -> T:
    """`build()` once per key and Settings in `ctx.cache` (LRU, CACHE_MAX entries). Lists and
    dicts come back as deep copies so a caller can't change the cached value; DataFrames are
    immutable and shared. Contexts without a cache (test fakes) just build."""
    cache = getattr(ctx, "cache", None)
    if cache is None:
        return build()
    settings = getattr(ctx, "settings", None)
    if settings is not None:  # values depend on Settings: a changed setting can't hit a stale entry
        key = f"{settings.model_dump_json()}|{key}"
    if key in cache:
        value = cache.pop(key)
        cache[key] = value
    else:
        value = build()
        cache[key] = value
        while len(cache) > CACHE_MAX:
            cache.pop(next(iter(cache)))
    return copy.deepcopy(value) if isinstance(value, (list, dict)) else value


def load_context(var_dir: Path) -> Context:
    """Load models and every gold table from var/ (or an unpacked deploy bundle)."""
    engine = load_engine(var_dir)
    with (var_dir / "models" / "m2.pkl").open("rb") as fh:
        m2 = pickle.load(fh)
    gold = {p.stem: pl.read_parquet(p) for p in sorted((var_dir / "gold").glob("*.parquet"))}
    teams = gold["teams"]
    return Context(
        engine=engine,
        m2=m2,
        gold=gold,
        duo=pl.read_parquet(var_dir / "models" / "m5_duo_synergy.parquet"),
        triggers=pl.read_parquet(var_dir / "models" / "m4_triggers.parquet"),
        trigger_teams=pl.read_parquet(var_dir / "models" / "m4_trigger_teams.parquet")
        if (var_dir / "models" / "m4_trigger_teams.parquet").exists()
        else None,
        champions=set(gold["champ_role_baseline"]["champion"].to_list()),
        team_names=dict(zip(teams["team_id"], teams["name"], strict=True)),
        settings=load_settings(var_dir),
        var_dir=var_dir,
    )
