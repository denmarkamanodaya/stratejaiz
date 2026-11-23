"""LocalFeedSource: streams GRID LoL feeds from the local data repo (P0 smoke, extended in P1).

Files are zstd-compressed JSON Lines, one envelope per line (data repo `AGENTS.md`). We stream
line by line and never decompress to disk. The data repo is read-only.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from compression import zstd
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import orjson


@dataclass(frozen=True, slots=True)
class SeriesRef:
    """One row of `lol/series.csv`."""

    series_id: str
    file: Path


class LocalFeedSource:
    """Reads `lol/series.csv` and streams envelopes for one series at a time."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._index_path = data_dir / "lol" / "series.csv"

    def list_series(self) -> list[SeriesRef]:
        """Return every LoL series listed in the index, in file order."""
        with self._index_path.open(newline="", encoding="utf-8") as fh:
            return [
                SeriesRef(series_id=row["series_id"], file=self._data_dir / row["file"])
                for row in csv.DictReader(fh)
            ]

    def iter_envelopes(self, series: SeriesRef) -> Iterator[dict[str, Any]]:
        """Yield the envelopes of one series, in `sequenceNumber` order (file order)."""
        with zstd.open(series.file, "rb") as fh:
            for line in fh:
                if line.strip():
                    yield orjson.loads(line)
