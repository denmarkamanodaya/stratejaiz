"""Smoke tests for LocalFeedSource. Synthetic fixtures only; the real-data test checks keys, never
prints or stores rows (CLAUDE.md hard rules 1 and 10)."""

import os
from compression import zstd
from pathlib import Path

import orjson
import pytest

from stratejaiz.config import load_config
from stratejaiz.sources.local_feed import LocalFeedSource

ENVELOPE_KEYS = {"id", "correlationId", "occurredAt", "seriesId", "sequenceNumber", "events"}


def _write_synthetic_repo(root: Path) -> None:
    (root / "lol").mkdir(parents=True)
    (root / "lol" / "series.csv").write_text(
        "series_id,event,stage,scheduled_start,teams,file\n"
        "1,Test Cup,Groups,2026-01-01T00:00:00Z,A vs B,lol/events_1_grid.jsonl.zst\n",
        encoding="utf-8",
    )
    envelopes = [
        {
            "id": "e1",
            "correlationId": "c",
            "occurredAt": "2026-01-01T00:00:00.000Z",
            "seriesId": "1",
            "sequenceNumber": 1,
            "events": [],
        },
        {
            "id": "e2",
            "correlationId": "c",
            "occurredAt": "2026-01-01T00:00:01.000Z",
            "seriesId": "1",
            "sequenceNumber": 2,
            "events": [],
        },
    ]
    payload = b"".join(orjson.dumps(e) + b"\n" for e in envelopes)
    (root / "lol" / "events_1_grid.jsonl.zst").write_bytes(zstd.compress(payload))


def test_streams_synthetic_envelopes_in_file_order(tmp_path):
    _write_synthetic_repo(tmp_path)
    source = LocalFeedSource(tmp_path)

    [series] = source.list_series()
    envelopes = list(source.iter_envelopes(series.series_id))

    assert series.series_id == "1"
    assert [e["sequenceNumber"] for e in envelopes] == [1, 2]


@pytest.mark.skipif(
    not (load_config(os.environ).data_dir / "lol" / "series.csv").exists(),
    reason="STL_DATA_DIR not present",
)
def test_reads_first_envelope_of_a_real_lol_feed():
    source = LocalFeedSource(load_config(os.environ).data_dir)

    series = source.list_series()[0]
    first = next(source.iter_envelopes(series.series_id))

    assert first.keys() >= ENVELOPE_KEYS
    assert first["seriesId"] == series.series_id
    for event in first["events"]:
        assert (
            event["type"] == f"{event['actor']['type']}-{event['action']}-{event['target']['type']}"
        )


@pytest.mark.skipif(
    not (load_config(os.environ).data_dir / "lol" / "series.csv").exists(),
    reason="STL_DATA_DIR not present",
)
def test_real_series_reconciles_kda_and_has_one_winner_per_game():
    from stratejaiz.ingest.transform import transform_series

    source = LocalFeedSource(load_config(os.environ).data_dir)
    series_id = source.list_series()[0].series_id

    report = transform_series(series_id, source.iter_envelopes(series_id)).report

    assert report["games"] >= 1
    assert report["kda_mismatches"] == []
    assert report["games_without_one_winner"] == []
