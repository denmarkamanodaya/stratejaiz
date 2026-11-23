"""Bronze build IO: Parquet output, resumable manifest, reconciliation summary."""

from compression import zstd

import orjson
import polars as pl

from feed_builder import BLUE, ended, envelope, started
from stratejaiz.ingest import build as build_mod
from stratejaiz.ingest.build import build_bronze
from stratejaiz.ingest.reconcile import reconcile
from stratejaiz.sources.base import SeriesRef


def _feed(path, game_id):
    envs = [envelope(1, started(game_id)), envelope(2, ended(game_id, 1200, BLUE))]
    path.write_bytes(zstd.compress(b"".join(orjson.dumps(e) + b"\n" for e in envs)))


def test_builds_every_table_then_skips_unchanged_series(tmp_path):
    feed = tmp_path / "events_S1_grid.jsonl.zst"
    _feed(feed, "G1")
    refs = [SeriesRef("S1", feed)]

    first = build_bronze(refs, tmp_path / "var", workers=1)
    second = build_bronze(refs, tmp_path / "var", workers=1)

    assert (first.built, second.built, second.skipped) == (1, 0, 1)
    box = pl.read_parquet(tmp_path / "var" / "bronze" / "final_box" / "S1.parquet")
    assert box.height == 10
    for table in ("events", "player_snapshots", "draft"):
        assert (tmp_path / "var" / "bronze" / table / "S1.parquet").exists()


def test_a_code_change_forces_a_rebuild(tmp_path, monkeypatch):
    feed = tmp_path / "events_S1_grid.jsonl.zst"
    _feed(feed, "G1")
    refs = [SeriesRef("S1", feed)]
    build_bronze(refs, tmp_path / "var", workers=1)

    monkeypatch.setattr(build_mod, "code_version", lambda: "changed")
    again = build_bronze(refs, tmp_path / "var", workers=1)

    assert again.built == 1


def test_reconcile_flags_winner_and_game_count_differences():
    box = pl.DataFrame({
        "game_id": ["G1"] * 2 + ["G2"] * 2,
        "team_id": ["A", "B", "A", "B"],
        "won": [True, False, False, True],
        "played": [True] * 4,
    })  # fmt: skip
    meta = pl.DataFrame({
        "title": ["lol", "lol", "lol"],
        "game_id": ["G1", "G2", "G3"],
        "finished": ["True", "True", "True"],
        "winner_team_id": ["A", "A", "B"],
    })  # fmt: skip

    summary = reconcile(box, meta, {"S1": {"kda_mismatches": []}})

    assert summary["winner_mismatches_vs_meta"] == ["G2"]
    assert summary["missing_vs_meta"] == ["G3"]
    assert summary["kda_mismatch_count"] == 0
