"""Match source port: anything that lists series and streams their GRID envelopes (P1)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

Envelope = dict[str, Any]


@dataclass(frozen=True, slots=True)
class SeriesRef:
    """One series in a source index. `file` is where its feed lives."""

    series_id: str
    file: Path


class MatchSource(Protocol):
    """Lists series and streams their envelopes in `sequenceNumber` order."""

    def list_series(self) -> list[SeriesRef]: ...

    def iter_envelopes(self, series_id: str) -> Iterator[Envelope]: ...
