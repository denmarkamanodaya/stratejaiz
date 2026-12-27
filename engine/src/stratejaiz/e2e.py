"""`stratejaiz e2e`: end-to-end checks over real HTTP against a running server (stdlib only).

One script for every target: `--spawn` starts a local server with auth on and a throwaway random
password (kept in memory only); `--base URL` checks a server that is already running (the local
Docker image, then the AWS URL), with the demo password from the E2E_PASSWORD environment
variable when auth is on. Prints a table of status, latency and payload per check; exit 1 on any
failure. Real team and champion names come from /v1/meta at run time; nothing is committed.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

ROLES = ("top", "jungle", "mid", "bot", "support")
TIMEOUT_S = 60
PAYLOAD_LIMIT = 1_000_000
BUDGET_MS = {
    "timeline": 500,
    "prep": 1000,
    "decision": 500,
    "draft": 1000,
}  # draft coach scores each option
DEFAULT_BUDGET_MS = 300  # over HTTP, looser than the in-process 100 ms


@dataclass
class Check:
    name: str
    ok: bool
    status: int | None
    ms: float
    size: int
    note: str = ""


class Client:
    """Tiny HTTP client with a cookie jar (the session cookie)."""

    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, bytes, float]:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        start = time.perf_counter()
        try:
            with self.opener.open(req, timeout=TIMEOUT_S) as resp:
                payload = resp.read()
                status = resp.status
        except urllib.error.HTTPError as err:
            payload, status = err.read(), err.code
        return status, payload, (time.perf_counter() - start) * 1000


def _missing_n(node: Any, path: str = "$") -> list[str]:
    out = []
    if isinstance(node, dict):
        if any(k in node for k in ("p50", "p_win", "dwp", "depth")) and "n" not in node:
            out.append(path)
        for k, v in node.items():
            out += _missing_n(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += _missing_n(v, f"{path}[{i}]")
    return out


def run_checks(client: Client, password: str | None, auth_on: bool) -> list[Check]:
    """Every endpoint once, plus the auth flow when auth is on."""
    checks: list[Check] = []

    def record(
        name: str, method: str, path: str, body: Any = None, want: int = 200, validate: Any = None
    ) -> Any:
        status, payload, ms = client.call(method, path, body)
        ok, note, parsed = status == want, "", None
        if ok and want == 200 and payload[:1] in (b"{", b"["):
            parsed = json.loads(payload)
            if validate:
                note = validate(parsed) or ""
                ok = not note
        budget = BUDGET_MS.get(name.split()[0], DEFAULT_BUDGET_MS)
        if ok and want == 200 and ms > budget:
            ok, note = False, f"slow: {ms:.0f} ms > {budget} ms"
        checks.append(Check(name, ok, status, round(ms, 1), len(payload), note))
        return parsed

    record("healthz", "GET", "/healthz")
    if auth_on:
        record("auth: api without cookie", "GET", "/v1/meta", want=401)
        record(
            "auth: wrong password",
            "POST",
            "/v1/login",
            {"password": "wrong-" + secrets.token_hex(4)},
            want=401,
        )
        if not password:
            checks.append(Check("auth: login", False, None, 0, 0, "set E2E_PASSWORD"))
            return checks
        record("auth: login", "POST", "/v1/login", {"password": password})
    meta = record("meta", "GET", "/v1/meta")
    if not meta:
        return checks
    record("minimap image", "GET", "/dd/" + meta["minimap"])
    teams = sorted(meta["teams"], key=lambda t: t["games"], reverse=True)
    a, b = teams[0]["team_id"], teams[1]["team_id"]
    champs = meta["champions"]
    ours = [{"role": r, "champion": champs[r][0]} for r in ROLES]
    theirs = [{"role": r, "champion": champs[r][1]} for r in ROLES]
    match = {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs, "side": "blue"}

    def timeline_ok(t: dict) -> str | None:
        if len(t["frames"]) != 71:
            return f"{len(t['frames'])} frames"
        missing = _missing_n(t["frames"])
        return f"fields without n: {missing[:3]}" if missing else None

    record(
        "prep",
        "POST",
        "/v1/match/prep",
        match,
        validate=lambda p: None if p["plan"]["line"]["steps"] else "empty plan",
    )
    record("timeline", "POST", "/v1/match/timeline", match, validate=timeline_ok)
    record(
        "win paths",
        "POST",
        "/v1/match/win-paths",
        match,
        validate=lambda d: None if len(d["routes"]) == 3 else "no routes",
    )
    record(
        "story frames",
        "POST",
        "/v1/match/story-frames",
        match,
        validate=lambda d: (
            None if len(d["players"]) == 10 and len(d["power"]) == 71 else "bad frames"
        ),
    )
    record(
        "timeline (override)",
        "POST",
        "/v1/match/timeline",
        {**match, "override_t": 600, "overrides": {"gold_diff": 1500}},
        validate=_override_ok,
    )
    record(
        "decision",
        "POST",
        "/v1/match/decision",
        {**match, "t": 900},
        validate=lambda d: None if d["options"] else "no options",
    )
    record(
        "game plan (what-if)",
        "POST",
        "/v1/match/plan",
        {**match, "scenario": "behind"},
        validate=_plan_ok,
    )
    locked = [champs["mid"][0], champs["mid"][2]]
    record(
        "counter (Fearless)",
        "POST",
        "/v1/counter",
        {"role": "mid", "enemy": champs["mid"][1], "locked": locked},
        validate=lambda rows: _no_locked(rows, set(locked)),
    )
    record(
        "draft coach (first pick)",
        "POST",
        "/v1/draft/coach",
        {"our_team": a, "their_team": b, "side": "blue"},
        validate=lambda d: None if d["who"] == "ours" and d["options"] else "no options",
    )
    record(
        "team scorecard",
        "GET",
        f"/v1/teams/{b}/scorecard",
        None,
        validate=lambda d: (
            None if d["overall"] is not None and len(d["areas"]) == 5 else "no score"
        ),
    )
    record(
        "playbook styles",
        "GET",
        f"/v1/draft/playbook?team={b}",
        None,
        validate=lambda d: None if d["styles"] else "no styles",
    )
    record(
        "team changes",
        "GET",
        f"/v1/teams/{b}/changes",
        None,
        validate=lambda d: None if "items" in d else "no changes",
    )
    record(
        "draft story (done)",
        "POST",
        "/v1/draft/story",
        {k: match[k] for k in ("our_team", "their_team", "side", "ours", "theirs")},
        validate=lambda d: None if d["phase"] == "done" and d["headline"] else "no draft story",
    )
    record(
        "insights (heroes)",
        "POST",
        "/v1/insights",
        {**match, "scope": "heroes"},
        validate=lambda d: None if 1 <= len(d["story"]) <= 5 else "no heroes story",
    )
    record(
        "insights (opponent)",
        "POST",
        "/v1/insights",
        {**match, "scope": "opponent"},
        validate=lambda d: None if 1 <= len(d["story"]) <= 5 else "no ranked story",
    )
    record(
        "player duels",
        "POST",
        "/v1/match/players",
        match,
        validate=lambda d: (
            None
            if len(d["duels"]) == 5 and all(x["theirs"] for x in d["duels"])
            else "missing duels"
        ),
    )
    record(
        "Baron and teamfights",
        "GET",
        f"/v1/fights/{b}?side=red",
        validate=lambda f: (
            None
            if f["took"] and len(f["phases"]) == 3 and f["after_win"]["n"] > 0
            else "missing Baron window, phases or follow-ups"
        ),
    )
    record(
        "dragons and Herald",
        "GET",
        f"/v1/dragons/{b}?side=red",
        validate=lambda d: (
            None
            if len(d["elements"]) == 6 and d["herald"]["drops"] > 0
            else "missing elements or Herald drops"
        ),
    )
    record(
        "draft shift by game (Fearless)",
        "GET",
        f"/v1/draft/shift/{b}",
        validate=lambda s: (
            None
            if len(s["games"]) == 5 and s["games"][0]["picks"] and s["early_games"] > 0
            else "missing games or picks"
        ),
    )
    record(
        "vision (their wards)",
        "GET",
        f"/v1/vision/{b}?side=red",
        validate=lambda v: (
            None
            if len(v["phases"]) == 3 and all(p["team"] and p["hexes"] for p in v["phases"])
            else "missing phases or hexes"
        ),
    )
    record(
        "counter into",
        "POST",
        "/v1/counter/into",
        {"role": "mid", "champion": champs["mid"][0]},
        validate=lambda rows: (
            None
            if rows and all(r["ours"] == champs["mid"][0] for r in rows)
            else "empty or wrong side"
        ),
    )
    record(
        "items clock",
        "POST",
        "/v1/items/clock",
        {"champion": champs["mid"][0], "role": "mid", "clock_s": 600, "gold": 900},
    )
    record(
        "plan timeline",
        "POST",
        "/v1/plan/timeline",
        {k: match[k] for k in ("our_team", "their_team", "ours", "side")},
    )
    record(
        "state advise",
        "POST",
        "/v1/state/advise",
        {"our_team": a, "their_team": b, "t": 900, "overrides": {"gold_diff": 1500}},
    )
    record("scout", "POST", "/v1/scout", {"team": b})
    current = record("settings", "GET", "/v1/settings")
    if current and auth_on:
        record("settings read-only (demo)", "PUT", "/v1/settings", current["current"], want=403)
    record(
        "draft lineup",
        "GET",
        f"/v1/draft/lineup?team={b}",
        validate=lambda lu: (
            None
            if len({r["champion"] for r in lu["rows"] if r["champion"]})
            == len([r for r in lu["rows"] if r["champion"]])
            else "champion repeated"
        ),
    )
    record(
        "draft playbook",
        "GET",
        f"/v1/draft/playbook?team={b}",
        validate=lambda p: None if len(p["roles"]) == 5 else "missing roles",
    )
    record(
        "draft score",
        "POST",
        "/v1/draft/score",
        {"our_team": a, "their_team": b, "ours": ours, "theirs": theirs},
        validate=lambda s: None if s["overall"]["n_lanes_shown"] == 5 else "lanes not paired",
    )
    org = record(
        "orgs",
        "GET",
        f"/v1/orgs/{b}",
        validate=lambda o: (
            None
            if o["record"]["games"] == sum(h["games"] for h in o["head_to_head"])
            else "record and head-to-head disagree"
        ),
    )
    if org and org["head_to_head"]:
        record("org h2h", "GET", f"/v1/orgs/{b}/h2h/{org['head_to_head'][0]['opp_id']}")
    stats = record(
        "champions",
        "GET",
        "/v1/champions",
        validate=lambda c: None if c["rows"] and c["games"] else "no champion rows",
    )
    if stats:
        top = stats["rows"][0]
        record(
            "champion teams",
            "GET",
            f"/v1/champions/{urllib.parse.quote(top['champion'])}/teams",
            validate=lambda t: (
                None
                if sum(r["picks"] for r in t["rows"]) == top["picks"]
                else "team picks do not add up"
            ),
        )
    record(
        "champion lab",
        "GET",
        f"/v1/champions/{urllib.parse.quote(theirs[0]['champion'])}/lab?role=top"
        f"&vs={urllib.parse.quote(ours[0]['champion'])}",
        validate=_lab_ok,
    )
    record(
        "champion builds",
        "POST",
        "/v1/champions/builds",
        {"picks": [{"champion": p["champion"], "role": p["role"]} for p in ours + theirs]},
        validate=lambda r: (
            None
            if len(r["builds"]) == 10 and all(b["items"] and b["n"] > 0 for b in r["builds"])
            else "a drafted champion has no build"
        ),
    )
    series = [[champs["top"][0], champs["jungle"][0]], [champs["bot"][0]]]
    lock_set = {c for g in series for c in g}

    def board_ok(board: dict) -> str | None:
        shown = {c["champion"] for p in board["their_pools"].values() for c in p["comfort"]}
        shown |= {x["champion"] for x in board["ban_suggestions"]}
        return "locked suggested" if shown & lock_set else None

    record(
        "draft board (Fearless)",
        "POST",
        "/v1/draft/board",
        {"our_team": a, "their_team": b, "series_picks": series, "game_number": 3},
        validate=board_ok,
    )
    record(
        "prep (locked champion refused)",
        "POST",
        "/v1/match/prep",
        {**match, "series_picks": [[ours[0]["champion"]]]},
        want=422,
    )
    q = urllib.parse.urlencode(
        {"our_team": a, "their_team": b, "ours": _comp(ours), "theirs": _comp(theirs)}
    )
    record("export prep.md", "GET", f"/v1/export/prep.md?{q}")
    record("export scout.csv", "GET", f"/v1/export/scout.csv?team={b}")
    record(
        "ask (engine mode)",
        "POST",
        "/v1/ask",
        {"question": "What is their record?", "context": {"our_team": a, "their_team": b}},
        validate=_ask_ok,
    )
    ask_ctx = {"our_team": a, "their_team": b, "side": "blue"}
    for question, intent in ASK_SAMPLES:
        record(
            f"ask: {intent}",
            "POST",
            "/v1/ask",
            {"question": question, "context": ask_ctx},
            validate=lambda out, intent=intent: _ask_answered(out, intent),
        )
    record("openapi", "GET", "/openapi.json")
    big = [c for c in checks if c.size > PAYLOAD_LIMIT]
    for c in big:
        c.ok, c.note = False, f"payload {c.size} bytes > 1 MB"
    return checks


ASK_STATUSES = {"answered", "clarify", "unknown"}


def _ask_ok(out: dict) -> str | None:
    if out.get("status") not in ASK_STATUSES:
        return f"bad status: {out.get('status')}"
    return None if out["status"] != "unknown" or out["suggestions"] else "unknown, no suggestions"


# Five sample questions answered from engine numbers (PQ Q3); `their` / `our` = the context teams.
ASK_SAMPLES = (
    ("What is their record?", "team_record"),
    ("How often do they take first dragon?", "first_objective"),
    ("Who counters Rumble top?", "counters"),
    ("What's our draft chance?", "draft_chance"),
    ("What happens if we lose first dragon?", "swing"),
)


def _ask_answered(out: dict, intent: str) -> str | None:
    if out.get("status") != "answered" or out.get("intent") != intent:
        return f"want answered {intent}, got {out.get('status')} {out.get('intent')}"
    if not out["parts"]:
        return "no parts"
    bad = [
        p
        for p in out["parts"]
        if p["kind"] == "number" and p["n"] is not None and p["low_data"] != (p["n"] < 10)
    ]
    return f"low_data flag wrong on {len(bad)} parts" if bad else None


def _override_ok(t: dict) -> str | None:
    return None if t["frames"][30]["wp"]["basis"] == "similar pro games" else "no override"


def _plan_ok(p: dict) -> str | None:
    applied = [ph["scenario_applied"] for ph in p["phases"]]
    if applied != [False, True, True]:
        return f"scenario applied {applied}"
    return None if len(p["lanes"]) == 5 and p["if_then"] else "missing lanes or if/then"


def _lab_ok(lab: dict) -> str | None:
    core = lab["build"]["core"]
    if not core or not core["items"] or core["n"] <= 0:
        return "no core build"
    partners = lab["synergy"]["best"] + lab["synergy"]["worst"]
    if not partners or any(p["low_data"] != (p["n"] < 10) for p in partners):
        return "synergy missing or low_data flag wrong"
    if any(c["n"] < 8 for c in lab["counter"]):
        return "counter item below support"
    return None


def _no_locked(rows: list[dict], locked: set[str]) -> str | None:
    return "locked suggested" if {r["champion"] for r in rows} & locked else None


def _comp(picks: list[dict[str, str]]) -> str:
    return ",".join(f"{p['role']}:{p['champion']}" for p in picks)


def check_base(base: str) -> list[Check]:
    """Check a running server; auth is detected from a 401 on /v1/meta (password: E2E_PASSWORD)."""
    client = Client(base)
    auth_on = client.call("GET", "/v1/meta")[0] == 401
    return run_checks(client, os.environ.get("E2E_PASSWORD"), auth_on)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def spawn_and_check() -> list[Check]:
    """Start `stratejaiz serve` with auth on and a throwaway password, check it, stop it."""
    from stratejaiz.api.auth import hash_password

    password = secrets.token_urlsafe(18)
    port = _free_port()
    env = {
        **os.environ,
        "DEMO_AUTH": "on",
        "DEMO_PASSWORD_HASH": hash_password(password),
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "OMP_NUM_THREADS": "1",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "stratejaiz.cli", "serve", "--port", str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        client = Client(base)
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                if client.call("GET", "/healthz")[0] == 200:
                    break
            except OSError:
                time.sleep(0.5)
        else:
            return [Check("server start", False, None, 0, 0, "no answer within 90 s")]
        return run_checks(client, password, auth_on=True)
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def report(checks: list[Check]) -> str:
    """Plain-text table, one row per check."""
    lines = [f"{'check':34} {'ok':4} {'status':6} {'ms':>8} {'bytes':>9}  note"]
    for c in checks:
        lines.append(
            f"{c.name:34} {'yes' if c.ok else 'NO':4} {c.status or '-'!s:6} "
            f"{c.ms:8.1f} {c.size:9d}  {c.note}"
        )
    passed = sum(c.ok for c in checks)
    lines.append(f"{passed}/{len(checks)} checks passed")
    return "\n".join(lines)
