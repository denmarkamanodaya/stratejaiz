"""API latency benchmark (P7 exit): 200 requests per endpoint through the ASGI app in-process,
with varied inputs so caches do not flatter the numbers. Writes docs/eval/<date>-api.md."""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any

from stratejaiz.advise.context import ROLES, load_context
from stratejaiz.api.app import create_app
from stratejaiz.config import Config

REQUESTS = 200
BUDGET_MS = {"/v1/match/prep": 1000, "/v1/match/timeline": 300, "/v1/match/decision": 300}
DEFAULT_BUDGET_MS = 100


async def _call(app: Any, method: str, path: str, body: Any) -> tuple[int, int]:
    raw = b"" if body is None else json.dumps(body).encode()
    p, _, q = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": p,
        "raw_path": p.encode(),
        "query_string": q.encode(),
        "headers": [(b"host", b"bench"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("bench", 80),
        "root_path": "",
    }
    msgs: list[dict[str, Any]] = []
    done = False

    async def receive() -> dict[str, Any]:
        nonlocal done
        if not done:
            done = True
            return {"type": "http.request", "body": raw, "more_body": False}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(m: dict[str, Any]) -> None:
        msgs.append(m)

    await app(scope, receive, send)
    status = next(m["status"] for m in msgs if m["type"] == "http.response.start")
    size = sum(len(m.get("body", b"")) for m in msgs if m["type"] == "http.response.body")
    return status, size


def run(var_dir: Path) -> list[dict[str, Any]]:
    """p50/p95 per endpoint over 200 varied requests."""
    ctx = load_context(var_dir)
    app = create_app(ctx, Config(Path("."), var_dir, None, False))
    teams = ctx.table("teams").sort("games", descending=True)["team_id"].to_list()[:8]
    base = ctx.table("champ_role_baseline").sort("n", descending=True)
    pool = {r: base.filter(base["role"] == r)["champion"].to_list()[:12] for r in ROLES}

    def comps(i: int) -> tuple[list[dict], list[dict]]:
        ours = [{"role": r, "champion": pool[r][i % 6]} for r in ROLES]
        theirs = [{"role": r, "champion": pool[r][6 + i % 6]} for r in ROLES]
        return ours, theirs

    def match(i: int) -> dict[str, Any]:
        ours, theirs = comps(i)
        return {
            "our_team": teams[i % 4],
            "their_team": teams[4 + i % 4],
            "ours": ours,
            "theirs": theirs,
            "side": "blue" if i % 2 else "red",
        }

    cases: dict[str, Any] = {
        "/v1/meta": lambda i: ("GET", "/v1/meta", None),
        "/v1/match/prep": lambda i: ("POST", "/v1/match/prep", match(i)),
        "/v1/match/timeline": lambda i: ("POST", "/v1/match/timeline", match(i)),
        "/v1/match/decision": lambda i: (
            "POST",
            "/v1/match/decision",
            {**match(i), "t": 360 + 30 * (i % 50)},
        ),
        "/v1/counter": lambda i: (
            "POST",
            "/v1/counter",
            {"role": "mid", "enemy": pool["mid"][i % 12]},
        ),
        "/v1/items/clock": lambda i: (
            "POST",
            "/v1/items/clock",
            {"champion": pool["mid"][i % 12], "role": "mid", "clock_s": 300 + 10 * i, "gold": 800},
        ),
        "/v1/plan/timeline": lambda i: (
            "POST",
            "/v1/plan/timeline",
            {k: match(i)[k] for k in ("our_team", "their_team", "ours", "side")},
        ),
        "/v1/state/advise": lambda i: (
            "POST",
            "/v1/state/advise",
            {
                "our_team": teams[0],
                "their_team": teams[1],
                "t": 600 + 30 * (i % 40),
                "overrides": {"gold_diff": 50 * i},
            },
        ),
        "/v1/scout": lambda i: ("POST", "/v1/scout", {"team": teams[i % 8]}),
        "/v1/draft/board": lambda i: (
            "POST",
            "/v1/draft/board",
            {"our_team": teams[0], "their_team": teams[i % 8 or 1], "game_number": 1 + i % 3},
        ),
    }
    results = []
    for name, make in cases.items():
        times, sizes = [], []
        for i in range(REQUESTS):
            method, path, body = make(i)
            start = time.perf_counter()
            status, size = asyncio.run(_call(app, method, path, body))
            times.append((time.perf_counter() - start) * 1000)
            sizes.append(size)
            if status != 200:
                raise RuntimeError(f"{name} returned {status}")
        p95 = statistics.quantiles(times, n=20)[18]
        budget = BUDGET_MS.get(name, DEFAULT_BUDGET_MS)
        results.append(
            {
                "endpoint": name,
                "p50_ms": round(statistics.median(times), 1),
                "p95_ms": round(p95, 1),
                "budget_ms": budget,
                "ok": p95 < budget,
                "max_bytes": max(sizes),
            }
        )
    return results


def write_api_report(var_dir: Path, out_dir: Path) -> Path:
    """Run the benchmark and write docs/eval/<date>-api.md."""
    rows = run(var_dir)
    date = time.strftime("%Y-%m-%d")
    lines = [
        f"# API latency, {date}",
        "",
        f"{REQUESTS} varied requests per endpoint, in-process ASGI, one OpenMP thread.",
        "",
        "| Endpoint | p50 ms | p95 ms | Budget ms | OK | Max payload |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| `{r['endpoint']}` | {r['p50_ms']} | {r['p95_ms']} | {r['budget_ms']} | "
        f"{'yes' if r['ok'] else 'NO'} | {r['max_bytes'] / 1000:.0f} KB |"
        for r in rows
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{date}-api.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
