"""Ask composer (PQ Q3): handler facts plus fixed templates become typed answer parts. Pure.

Facts shape (built by `handlers.py`):

    {"lines":   [{"t": template key, "w": {word holes}, "x": {number holes}}],
     "options": [{"label": str, "t": key, "w": {...}, "x": {...}, "n": int | None}],
     "cites":   [cite key], "suggestions": [str], "note": str | None}

A number hole is `{"value": float, "unit": "pct"|"pts"|"games"|"clock"|"gold"|"count",
"n": int | None, "fmt": "ordinal"|"decimal" (optional)}`. Its value is copied from an engine
result by the handler; this module only formats it, never computes a new number (hard rule 3).
`low_data` is set here from n alone (n < 10, hard rule 4).
"""

from __future__ import annotations

import re
from typing import Any

from stratejaiz.advise.ask.templates import TEMPLATES

LOW_DATA_N = 10
_HOLE = re.compile(r"\{(#?)(\w+)\}")

CITES: dict[str, tuple[str, str]] = {
    "orgs": ("Orgs", "#orgs"),
    "champions": ("Champions", "#champions"),
    "stratejaiz": ("Stratejaiz", "#stratejaiz"),
    "open": ("Draft", "#stratejaiz/open"),
    "plan": ("Game plan", "#stratejaiz/plan"),
    "settings": ("Settings", "#settings"),
}


def low_data(n: int | None) -> bool | None:
    """True when a stat rests on fewer than 10 games (hard rule 4); None when it has no n."""
    return None if n is None else n < LOW_DATA_N


def _ordinal(k: int) -> str:
    suffix = "th" if 10 <= k % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suffix}"


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def display(num: dict[str, Any]) -> str:
    """The display string for one number hole, e.g. "57%", "+12 pts", "13:40", "22 of 24"."""
    v, unit, n = float(num["value"]), num["unit"], num.get("n")
    if unit == "pct":
        return f"{round(v * 100)}%"
    if unit == "pts":
        pts = round(v * 100)
        return f"{'+' if pts > 0 else '-' if pts < 0 else ''}{abs(pts)} pts"
    if unit == "clock":
        return _clock(v)
    if unit == "gold":
        return f"{'+' if v >= 0 else '-'}{abs(round(v)):,} gold"
    if unit == "games":
        return f"{int(v)} of {n}" if n is not None else f"{int(v)}"
    if num.get("fmt") == "ordinal":
        return _ordinal(round(v))
    if num.get("fmt") == "decimal":
        return f"{v:,.1f}"
    return f"{round(v):,}"


def number_part(num: dict[str, Any]) -> dict[str, Any]:
    """One typed number part from a facts number hole."""
    n = num.get("n")
    return {
        "kind": "number",
        "text": display(num),
        "value": float(num["value"]),
        "unit": num["unit"],
        "n": n,
        "low_data": low_data(n),
    }


def render(key: str, words: dict[str, str], nums: dict[str, dict[str, Any]]) -> list[dict]:
    """One template as parts: text pieces with the word holes filled, numbers as number parts."""
    template = TEMPLATES[key]
    parts: list[dict[str, Any]] = []
    pos = 0
    text = ""
    for m in _HOLE.finditer(template):
        text += template[pos : m.start()]
        pos = m.end()
        if m.group(1):
            if text:
                parts.append({"kind": "text", "text": text})
                text = ""
            parts.append(number_part(nums[m.group(2)]))
        else:
            text += words[m.group(2)]
    text += template[pos:]
    if text:
        parts.append({"kind": "text", "text": text})
    return parts


def _flat(parts: list[dict[str, Any]]) -> str:
    return "".join(p["text"] for p in parts)


def _option(opt: dict[str, Any]) -> dict[str, Any]:
    n = opt.get("n")
    return {
        "label": opt["label"],
        "detail": _flat(render(opt["t"], opt.get("w", {}), opt.get("x", {}))),
        "n": n,
        "low_data": low_data(n),
    }


def _merge(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join neighbouring text parts, so the drawer gets whole sentences between numbers."""
    out: list[dict[str, Any]] = []
    for p in parts:
        if p["kind"] == "text" and out and out[-1]["kind"] == "text":
            out[-1] = {"kind": "text", "text": out[-1]["text"] + p["text"]}
        else:
            out.append(p)
    return out


def compose(
    parsed: dict[str, Any], facts: dict[str, Any], note: str | None = None
) -> dict[str, Any]:
    """An `AskOut`-shaped answer from the parse result and the handler's facts."""
    parts: list[dict[str, Any]] = []
    for line in facts.get("lines", []):
        parts += render(line["t"], line.get("w", {}), line.get("x", {}))
    notes = [s for s in (note, facts.get("note")) if s]
    return {
        "status": "answered",
        "intent": parsed["intent"],
        "slots": parsed.get("slots", {}),
        "parts": _merge(parts)[:40],
        "options": [_option(o) for o in facts.get("options", [])][:10],
        "cites": [{"label": CITES[c][0], "href": CITES[c][1]} for c in facts.get("cites", [])],
        "suggestions": list(facts.get("suggestions", []))[:10],
        "note": "; ".join(notes) or None,
    }
