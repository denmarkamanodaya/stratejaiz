"""Markdown and CSV exports ("no more spreadsheets", P7). Pure: advice output in, text out."""

from __future__ import annotations

import csv
import io
from typing import Any


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _signed(x: float) -> str:
    """A change in win chance as signed percentage points (U+2212 minus): 0.094 -> "+9.4"."""
    sign = "+" if x >= 0 else "\u2212"
    return f"{sign}{abs(x) * 100:.1f}"


def _pts(x: float) -> str:
    """A change in win chance in percentage points, as the drawers print it: 0.094 -> "+9.4 pts"."""
    return f"{_signed(x)} pts"


def prep_markdown(prep: dict[str, Any]) -> str:
    """Match Prep as a printable brief (aggregates only, with n everywhere)."""
    lines = [
        f"# Match Prep: {prep['our_team']['name']} vs {prep['their_team']['name']}",
        "",
        f"Side: {prep['side']} · game {prep['game_number']} · even-game start WP "
        f"{_pct(prep['verdict']['start_wp'])} · lane edge {prep['verdict']['lane_edge']:+.3f} "
        f"({prep['verdict'].get('lanes_counted', 0)} lanes with 10+ games)",
        "",
        "## Lanes",
        "",
        "| Role | Ours | Theirs | Lane win | GD15 | n |",
        "|---|---|---|---|---|---|",
    ]
    for lane in prep["lanes"]:
        flag = " (low data)" if lane["low_data"] else ""
        gd = "n/a" if lane["gd15"] is None else f"{lane['gd15']:+.0f}"
        lines.append(
            f"| {lane['role']} | {lane['ours']} | {lane['theirs']} | "
            f"{_pct(lane['p_win'])} | {gd} | "
            f"{lane['n']}{flag} |"
        )
    plan = prep["plan"]
    lines += ["", "## Options by the clock (pros in similar states)", ""]
    for step in plan["line"]["steps"]:
        lines.append(
            f"- {step['t'] // 60}:{step['t'] % 60:02d} {step['action']}: "
            f"WP after {_pct(step['wp_after'])} "
            f"({_pts(step['dwp'])}, n = {step['n']})"
        )
    lines += ["", "Ranked options at the first decision point:", ""]
    now = plan["start_wp"]  # ci90 is on the win chance; print it as a change, like dwp (M12)
    for opt in plan["options"]:
        lo, hi = (c - now for c in opt["ci90"])
        lines.append(
            f"- {opt['action']}: {_pts(opt['dwp'])} (90% {_signed(lo)} to {_pts(hi)}, "
            f"n = {opt['n']})"
        )
    lines += ["", f"_{plan['caveat']}_", "", "## Builds", ""]
    for b in prep["builds"]:
        core = b["core"][0]["path"] if b["core"] else "n/a"
        sit = ", ".join(f"{s['item']} ({s['why']})" for s in b["situational"]) or "none"
        lines.append(f"- **{b['champion']}** ({b['role']}): core {core}; situational {sit}")
    lines += ["", "## Power-spike windows", ""]
    for w in prep["spikes"]["windows"]:
        lines.append(f"- {w['kind']}: {w['from']}-{w['to']} min")
    lines += ["", "Pro history, not a guarantee. Coaching tool; options, not orders.", ""]
    return "\n".join(lines)


def rows_csv(rows: list[dict[str, Any]]) -> str:
    """CSV of flat dict rows (nested values are written as text)."""
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: v if isinstance(v, (int, float, str)) or v is None else str(v)
                for k, v in row.items()
            }
        )
    return buf.getvalue()


def scout_markdown(report: dict[str, Any]) -> str:
    """Scout report brief."""
    lines = [f"# Scouting: {report['name']}", "", "## Roster", ""]
    lines += [
        f"- {r['role']}: {r['player_name']} ({r['games']} of last 10 games)"
        for r in report["roster"]
    ]
    lines += ["", "## Draft priority (all games)", ""]
    for phase, rows in report["draft_priority"].items():
        picks = ", ".join(f"{r['champion']} {r['rate']:.0%}" for r in rows) or "none"
        lines.append(f"- {phase}: {picks}")
    lines += [
        "",
        "Rates are per team game, weighted toward the team's recent patches; n in the tables.",
        "",
    ]
    return "\n".join(lines)


def draft_markdown(board: dict[str, Any]) -> str:
    """Fearless draft board brief."""
    lines = [
        f"# Draft board, game {board['game_number']}",
        "",
        f"Locked: {', '.join(board['locked']) or 'none'}",
        "",
        "## Their remaining comfort picks",
        "",
    ]
    for role, pool in board["their_pools"].items():
        picks = ", ".join(f"{c['champion']} (n = {c['n']})" for c in pool["comfort"]) or "none"
        lines.append(f"- {role} ({pool['player']}): {picks}")
    lines += ["", "## Ban options", ""]
    lines += [f"- {b['champion']} ({b['score']})" for b in board["ban_suggestions"]]
    lines += ["", board["note"], ""]
    return "\n".join(lines)
