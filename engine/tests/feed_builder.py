"""Builds synthetic GRID envelopes for tests. Invented ids and numbers only; no real data."""

from __future__ import annotations

from typing import Any

BLUE, RED = "T1", "T2"
DEFAULT_STATS: dict[str, Any] = {
    "kills": 0,
    "deaths": 0,
    "killAssistsGiven": 0,
    "money": 500,
    "netWorth": 500,
    "totalMoneyEarned": 500,
    "experiencePoints": 0,
    "alive": True,
    "participationStatus": "active",
}
PLAYERS = {BLUE: ["b1", "b2", "b3", "b4", "b5"], RED: ["r1", "r2", "r3", "r4", "r5"]}


def player_state(pid: str, **fields: Any) -> dict[str, Any]:
    return {"id": pid, "character": {"name": f"Champ-{pid}"}, **fields}


def full_game(
    game_id: str,
    clock: int,
    *,
    seq: int = 1,
    started: bool = True,
    finished: bool = False,
    winner: str | None = None,
    stats: dict[str, dict[str, Any]] | None = None,
    extra_players: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """A complete game state: two teams of five, every player with zeroed stats by default."""
    stats = stats or {}
    teams = []
    for team_id, side in ((BLUE, "blue"), (RED, "red")):
        players = [
            player_state(pid, **(DEFAULT_STATS | stats.get(pid, {}))) for pid in PLAYERS[team_id]
        ]
        players += (extra_players or {}).get(team_id, [])
        teams.append(
            {"id": team_id, "name": f"Team {team_id}", "side": side, "won": winner == team_id,
             "players": players}
        )  # fmt: skip
    return {
        "id": game_id,
        "sequenceNumber": seq,
        "started": started,
        "finished": finished,
        "clock": {"currentSeconds": clock},
        "teams": teams,
        "draftActions": [
            {
                "sequenceNumber": 1,
                "type": "ban",
                "drafter": {"id": BLUE},
                "draftable": {"id": "c-x", "name": "Banned"},
            },
            {
                "sequenceNumber": 2,
                "type": "pick",
                "drafter": {"id": BLUE},
                "draftable": {"id": "c-b1", "name": "Champ-b1"},
            },
        ],
    }


def event(
    etype: str,
    *,
    actor: dict[str, Any] | None = None,
    target: dict[str, Any] | None = None,
    state_games: list[dict[str, Any]] | None = None,
    full: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    actor_type, action, target_type = _split(etype)
    ev: dict[str, Any] = {
        "id": extra.pop("id", None) or f"ev-{etype}-{id(actor)}-{id(target)}",
        "type": etype,
        "includesFullState": full,
        "actor": {"type": actor_type, **(actor or {})},
        "action": action,
        "target": {"type": target_type, **(target or {})},
        **extra,
    }
    if state_games is not None:
        ev["seriesState"] = {"games": state_games}
    return ev


def _split(etype: str) -> tuple[str, str, str]:
    actor_type, rest = etype.split("-", 1)
    action, target_type = rest.rsplit("-", 1)
    return actor_type, action, target_type


def envelope(seq: int, *events: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"env-{seq}",
        "correlationId": "c",
        "occurredAt": f"2026-01-01T00:00:{seq % 60:02d}.000Z",
        "seriesId": "S1",
        "sequenceNumber": seq,
        "events": list(events),
    }


def clock_only(game_id: str, clock: int) -> dict[str, Any]:
    """A partial game state carrying only the clock (as most GRID events do)."""
    return {"id": game_id, "clock": {"currentSeconds": clock}}


def started(game_id: str, seq: int = 1) -> dict[str, Any]:
    return event(
        "series-started-game",
        target={"id": game_id},
        state_games=[full_game(game_id, 0, seq=seq)],
        full=True,
    )


def ended(game_id: str, clock: int, winner: str, **kwargs: Any) -> dict[str, Any]:
    return event(
        "series-ended-game",
        target={"id": game_id},
        state_games=[full_game(game_id, clock, finished=True, winner=winner, **kwargs)],
        full=True,
    )
