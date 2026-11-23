"""Data Dragon client with a write-once disk cache (P3). Adapter: the only network code in P3.

Data Dragon is Riot's public static-data CDN (no key). Riot policy lists it as a usable asset
(D-31). Every file is fetched once into `var/ddragon/<version>/` and read from disk afterwards,
so builds after the first one work offline.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

BASE_URL = "https://ddragon.leagueoflegends.com"
TIMEOUT_S = 30
RETRIES = 3
USER_AGENT = "stratejaiz-build"

Fetch = Callable[[str], bytes]


def http_fetch(url: str) -> bytes:
    """GET `url` with a timeout and capped retries (1 s, 2 s backoff)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                return response.read()
        except OSError:
            if attempt == RETRIES - 1:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def patch_key(patch: str) -> tuple[int, ...]:
    """Sortable key for a patch or version string ("15.10" -> (15, 10))."""
    return tuple(int(p) for p in patch.split(".") if p.isdigit())


def version_for_patch(patch: str, versions: list[str]) -> str:
    """Data Dragon version for a game patch: exact `X.Y.*` if present, else the nearest earlier.

    Raises `LookupError` when no version at or before the patch exists.
    """
    want = patch_key(patch)[:2]
    candidates = sorted((v for v in versions if patch_key(v)[:2] <= want), key=patch_key)
    if not candidates:
        raise LookupError(f"no Data Dragon version at or before patch {patch}")
    return candidates[-1]


class DDragon:
    """Reads Data Dragon JSON and images through the disk cache under `cache_dir`."""

    def __init__(self, cache_dir: Path, fetch: Fetch = http_fetch) -> None:
        self._cache = cache_dir
        self._fetch = fetch

    def _cached(self, rel: str, url: str) -> bytes:
        path = self._cache / rel
        if path.exists():
            return path.read_bytes()
        data = self._fetch(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        return data

    def versions(self) -> list[str]:
        """All published versions, newest first. Cached per build day."""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        raw = self._cached(f"versions-{day}.json", f"{BASE_URL}/api/versions.json")
        return [v for v in json.loads(raw) if not v.startswith("lolpatch")]

    def data(self, version: str, name: str) -> dict[str, Any]:
        """One `data/en_US/<name>.json` file for `version` (item, champion, championFull)."""
        rel = f"{version}/{name}.json"
        url = f"{BASE_URL}/cdn/{version}/data/en_US/{name}.json"
        return json.loads(self._cached(rel, url))

    def image(self, version: str, group: str, filename: str) -> Path:
        """Cache one icon (`group` = champion | item) and return its local path."""
        rel = f"{version}/img/{group}/{filename}"
        self._cached(rel, f"{BASE_URL}/cdn/{version}/img/{group}/{filename}")
        return self._cache / rel
