"""LocalFeedSource: streams GRID LoL feeds from the local data repo.

Files are zstd-compressed JSON Lines, one envelope per line (data repo `AGENTS.md`). We stream
line by line with `compression.zstd` + `orjson` and never decompress to disk. The data repo is
read-only.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from compression import zstd
from functools import cached_property
from pathlib import Path

import orjson

from stratejaiz.sources.base import Envelope, SeriesRef


class LocalFeedSource:
    """Reads `lol/series.csv` and streams envelopes for one series at a time."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._index_path = data_dir / "lol" / "series.csv"

    @cached_property
    def _index(self) -> dict[str, SeriesRef]:
        with self._index_path.open(newline="", encoding="utf-8") as fh:
            refs = (
                SeriesRef(series_id=row["series_id"], file=self._data_dir / row["file"])
                for row in csv.DictReader(fh)
            )
            return {ref.series_id: ref for ref in refs}

    def list_series(self) -> list[SeriesRef]:
        """Return every LoL series listed in the index, in file order."""
        return list(self._index.values())

    def iter_envelopes(self, series_id: str) -> Iterator[Envelope]:
        """Yield the envelopes of one series, in `sequenceNumber` order (file order)."""
        yield from iter_feed_file(self._index[series_id].file)


def iter_feed_file(path: Path) -> Iterator[Envelope]:
    """Stream envelopes from one `.jsonl.zst` feed file."""
    with zstd.open(path, "rb") as fh:
        for line in fh:
            if line.strip():
                yield orjson.loads(line)
