"""Name normalisation and the one alias table for GRID -> Data Dragon names (P3)."""

from __future__ import annotations

import re
import unicodedata

# Curly quotes written as code points so the source stays ASCII.
_QUOTES = str.maketrans(
    {chr(0x2018): "'", chr(0x2019): "'", chr(0x201C): '"', chr(0x201D): '"', "`": "'"}
)
_SPACE = re.compile(r"\s+")

# GRID name (normalised) -> Data Dragon name (normalised). Add an entry only when the build report
# lists an unmatched name; keep the reason next to it.
ALIASES: dict[str, str] = {}


def normalize(name: str) -> str:
    """NFC, straight quotes, collapsed whitespace, casefolded."""
    text = unicodedata.normalize("NFC", name).translate(_QUOTES)
    return _SPACE.sub(" ", text).strip().casefold()


def canonical(name: str) -> str:
    """Normalised name with the alias table applied."""
    key = normalize(name)
    return ALIASES.get(key, key)
