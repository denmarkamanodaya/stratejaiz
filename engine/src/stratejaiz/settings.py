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

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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
        0.52, ge=0.5, le=0.7, description="lane win chance at which our pick answers theirs"
    )
    min_player_games: int = Field(
        3, ge=1, le=20, description="fewest games on a champion to use a player's own record"
    )


class StorySettings(BaseModel):
    """How Play the plan adds up team power from gold, levels and power spikes (D-133)."""

    model_config = ConfigDict(extra="forbid")
    power_level_weight: float = Field(
        0.6, ge=0.0, le=5.0, description="power from each champion level (gold counts 1 per 1,000)"
    )
    power_spike_weight: float = Field(
        1.5, ge=0.0, le=10.0, description="power from each power spike a champion has reached"
    )


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usage: UsageSettings = Field(default_factory=UsageSettings)
    lane: LaneSettings = Field(default_factory=LaneSettings)
    story: StorySettings = Field(default_factory=StorySettings)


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
