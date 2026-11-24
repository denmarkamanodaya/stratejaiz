"""Tunable engine settings, one source for every screen (D-108).

Stored in `var/settings.json` (local, git-ignored), defaults in code. The Settings screen edits
them through the API; the hosted demo (DEMO_AUTH on) keeps the defaults read-only. The low-data
threshold (n < 10) is a hard rule (CLAUDE.md rule 4), not a setting.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

log = logging.getLogger(__name__)
FILENAME = "settings.json"


class UsageSettings(BaseModel):
    """How a team's games and wins on a champion combine into one usage score (0-100)."""

    model_config = ConfigDict(extra="forbid")
    weight_win_rate: float = Field(
        0.6,
        ge=0.0,
        le=1.0,
        description="share of the score from win rate; the rest is games played",
    )
    prior_games: float = Field(
        10.0,
        ge=0.0,
        le=50.0,
        description="K: average games blended in, pulling small records toward the average",
    )
    games_cap: int = Field(20, ge=5, le=100, description="games at which the volume part is full")
    min_games: int = Field(
        3,
        ge=1,
        le=20,
        description="fewest games for a champion to count as a usual pick or load into a lineup",
    )


class LaneSettings(BaseModel):
    """How a lane estimate blends player form with matchup games (D-109)."""

    model_config = ConfigDict(extra="forbid")
    form_prior_games: float = Field(
        10.0, ge=0.0, le=50.0, description="most games the player-form prior can weigh"
    )
    cover_threshold: float = Field(
        0.52,
        ge=0.5,
        le=0.7,
        description="side-neutral lane value (50% = an even lane) at which our pick answers theirs",
    )
    min_player_games: int = Field(
        3, ge=1, le=20, description="fewest games on a champion to use a player's own record"
    )
    push_at: float = Field(
        0.53,
        ge=0.5,
        le=0.6,
        description="side-neutral lane value at or above which the plan says push",
    )
    survive_at: float = Field(
        0.47,
        ge=0.4,
        le=0.5,
        description="side-neutral lane value at or below which the plan says survive",
    )

    @model_validator(mode="after")
    def _ordered(self) -> LaneSettings:
        if self.survive_at >= self.push_at:
            raise ValueError("survive_at must be below push_at")
        return self


class DraftSettings(BaseModel):
    """How the draft start uses team records (D-144, D-147)."""

    model_config = ConfigDict(extra="forbid")
    use_team_records: bool = Field(
        True, description="add both teams' side records to the start; off = side only"
    )
    min_shared_opponents: int = Field(
        2, ge=1, le=6, description="shared opponents (or any head-to-head) to compare records"
    )


class DragonSettings(BaseModel):
    """When an element counts as one they fight for or give up (D-116)."""

    model_config = ConfigDict(extra="forbid")
    fight_for: float = Field(0.60, ge=0.55, le=0.8, description="share of an element's drakes")
    give_up: float = Field(0.40, ge=0.2, le=0.45, description="share at or below which")

    @model_validator(mode="after")
    def _ordered(self) -> DragonSettings:
        if self.give_up >= self.fight_for:
            raise ValueError("give_up must be below fight_for")
        return self


class InsightSettings(BaseModel):
    """How strict the clear / maybe label is (D-136)."""

    model_config = ConfigDict(extra="forbid")
    fdr_q: float = Field(
        0.10, ge=0.05, le=0.2, description="Benjamini-Hochberg false-discovery rate per page"
    )


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usage: UsageSettings = Field(default_factory=UsageSettings)
    lane: LaneSettings = Field(default_factory=LaneSettings)
    draft: DraftSettings = Field(default_factory=DraftSettings)
    dragons: DragonSettings = Field(default_factory=DragonSettings)
    insights: InsightSettings = Field(default_factory=InsightSettings)


def defaults() -> Settings:
    return Settings()


def load_settings(var_dir: Path) -> Settings:
    """Saved settings, or the defaults when the file is missing or invalid (logged)."""
    path = var_dir / FILENAME
    if not path.exists():
        return defaults()
    try:
        return Settings.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError) as err:
        log.warning("settings file %s is invalid, using defaults: %s", path, err)
        return defaults()


def save_settings(var_dir: Path, settings: Settings) -> None:
    """Write atomically, so a crash never leaves a half-written file."""
    path = var_dir / FILENAME
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings.model_dump(), indent=1), encoding="utf-8")
    os.replace(tmp, path)
