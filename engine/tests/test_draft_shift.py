"""Draft shift by game number in a Fearless series (D-160). Synthetic counts only."""

import polars as pl
import pytest

from stratejaiz.advise.draft_shift import draft_shift

KEYS = ["team_id", "game_number", "action", "phase", "champion", "n", "team_games"]


class FakeCtx:
    def __init__(self, rows: list[tuple]) -> None:
        self.team_names = {"A": "Team A", "B": "Team B"}
        self.rows = pl.DataFrame(rows, schema=KEYS, orient="row")

    def table(self, name: str) -> pl.DataFrame:
        assert name == "draft_priority"
        return self.rows

    def check_team(self, team_id: str) -> None:
        assert team_id in self.team_names


@pytest.fixture
def ctx() -> FakeCtx:
    return FakeCtx(
        [
            ("A", "1", "pick", "P1-P3", "Ahri", 6, 12),
            ("A", "1", "pick", "P4-P5", "Ahri", 2, 12),
            ("A", "1", "ban", "B1-B3", "Vi", 9, 12),
            ("A", "2", "pick", "P1-P3", "Ahri", 1, 8),
            ("A", "3", "pick", "P1-P3", "Zed", 3, 5),
            ("A", "3", "pick", "P1-P3", "Lux", 1, 5),
            ("A", "*", "pick", "P1-P3", "Ahri", 9, 25),
            ("B", "1", "pick", "P1-P3", "Jinx", 4, 10),
        ]
    )


def test_counts_sum_over_draft_phases_and_ignore_the_all_games_row(ctx):
    first = draft_shift(ctx, "A")["games"][0]
    assert first["picks"] == [{"champion": "Ahri", "n": 8, "games": 12, "share": 0.6667}]
    assert first["bans"] == [{"champion": "Vi", "n": 9, "games": 12, "share": 0.75}]


def test_every_game_number_is_listed_and_thin_ones_are_flagged(ctx):
    games = draft_shift(ctx, "A")["games"]
    assert [(g["game_number"], g["games"], g["low_data"]) for g in games] == [
        (1, 12, False),
        (2, 8, True),
        (3, 5, True),
        (4, 0, True),
        (5, 0, True),
    ]
    assert games[3]["picks"] == [] and games[3]["main_share"] is None


def test_late_changes_compare_rates_and_skip_one_off_picks(ctx):
    out = draft_shift(ctx, "A")
    assert (out["early_games"], out["late_games"], out["low_data"]) == (20, 5, True)
    assert out["more_late"] == [{"champion": "Zed", "early_n": 0, "late_n": 3, "delta": 0.6}]
    assert out["less_late"] == [{"champion": "Ahri", "early_n": 9, "late_n": 0, "delta": -0.45}]


def test_no_late_games_means_no_claimed_change(ctx):
    out = draft_shift(ctx, "B")
    assert out["late_games"] == 0 and out["more_late"] == [] and out["less_late"] == []


def test_main_share_counts_picks_from_the_ten_most_picked_champions():
    rows = [("A", "1", "pick", "P1-P3", f"C{i:02}", 2, 10) for i in range(10)]
    rows += [("A", "3", "pick", "P1-P3", "C00", 1, 2), ("A", "3", "pick", "P1-P3", "New", 1, 2)]
    games = draft_shift(FakeCtx(rows), "A")["games"]
    assert games[0]["main_share"] == 1.0
    assert games[2]["main_share"] == 0.5
