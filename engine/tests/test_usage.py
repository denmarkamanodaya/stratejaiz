"""Usage score and settings (D-108): synthetic inputs only."""

import pytest

from stratejaiz.advise.usage import score_parts
from stratejaiz.settings import FILENAME, Settings, UsageSettings, load_settings, save_settings


def test_weight_one_scores_the_shrunk_win_rate_and_weight_zero_the_volume():
    pure_wr = score_parts(
        5, 5, 0.5, UsageSettings(weight_win_rate=1.0, prior_games=10, games_cap=20)
    )
    pure_volume = score_parts(
        5, 5, 0.5, UsageSettings(weight_win_rate=0.0, prior_games=10, games_cap=20)
    )

    assert pure_wr["shrunk_wr"] == pytest.approx((5 + 5) / (5 + 10), abs=1e-4)
    assert pure_wr["score"] == pytest.approx(100 * (10 / 15), abs=0.1)
    assert pure_volume["score"] == pytest.approx(100 * 5 / 20, abs=0.1)


def test_volume_is_capped_and_small_samples_are_flagged():
    many = score_parts(80, 40, 0.5, UsageSettings(games_cap=20))
    few = score_parts(3, 3, 0.5, UsageSettings())

    assert many["volume"] == 1.0
    assert few["low_data"] and not many["low_data"]


def test_settings_round_trip_and_invalid_files_fall_back_to_defaults(tmp_path):
    custom = Settings(
        usage=UsageSettings(weight_win_rate=0.8, prior_games=5, games_cap=30, min_games=4)
    )

    save_settings(tmp_path, custom)
    loaded = load_settings(tmp_path)
    (tmp_path / FILENAME).write_text('{"usage": {"weight_win_rate": 7}}', encoding="utf-8")
    broken = load_settings(tmp_path)

    assert loaded == custom
    assert broken == Settings()


def test_blend_uses_the_prior_without_matchup_games_and_the_matchup_with_many():
    from stratejaiz.advise.lane_estimate import blend

    assert blend(0, 0.6, 0.45, 10) == pytest.approx(0.45)
    assert blend(1000, 0.6, 0.45, 10) == pytest.approx(0.6, abs=0.002)
    assert blend(5, 0.52, 0.48, 5) == pytest.approx(0.50)
    assert blend(0, 0.53, 0.40, 0) == 0.53  # no evidence at all: the matchup model stands


def test_prior_compares_form_and_is_clamped():
    from stratejaiz.advise.lane_estimate import prior_of

    assert prior_of(0.0, 0.10, 0.10) == pytest.approx(0.5)  # equally strong on their picks
    assert prior_of(0.025, 0.0, 0.16) == pytest.approx(0.445)  # their comfort pick
    assert prior_of(0.0, 2.0, -2.0) == 0.95
