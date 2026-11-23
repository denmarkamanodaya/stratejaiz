"""Envelope stream -> bronze rows for one series. Pure: no env, no file IO (P1).

Rules (docs/01-data-contract.md, docs/phases/phase-1-ingest.md, LEARNING.md):
- The current game is the last `series-started-game` target id; `actor.state.game.id` is a player
  object id and is never used as a game id.
- Only games opened by `series-started-game` count. `seriesState` also lists unplayed slots
  (for example game 4 of a 3-0 series); those and any game rolled back by `series-!started-game`
  are dropped entirely.
- A team can list a sixth player: a bench substitute with no champion and no gold. Such rows are
  kept in `final_box` with `played = false` and left out of snapshots.
- Deaths come from `player-killed-player`, plus `team-killed-player` (executions) and
  `game-killed-player`, which have no champion killer.
- `seriesState` is a full snapshot only when `includesFullState` is true (about 2% of events);
  otherwise it carries changed fields only. We merge every partial state into a running per-game
  state (teams and players merged by id), so snapshots and the final box always see full values.
- Clock = `currentSeconds` of the current game, carried forward when absent.
- `player-!purchased-item` reverts the purchase named by `revertedEventId` (fallback: the latest
  unreverted purchase of the same item by the same player). Both rows are kept, flagged `reverted`.
- Item names come from purchase targets and inventory snapshots (id -> name map).
- Positions inside a fountain are flagged `in_base`, so later layers can exclude them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from stratejaiz.model.zones import in_fountain
from stratejaiz.sources.base import Envelope

SNAPSHOT_STEP_S = 10
"""Player snapshots are taken at most once per 10 s of game clock (silver resamples to 30 s)."""
MAX_CLOCK_S = 6000
"""Clock values outside 0..6000 s are feed glitches (728 events in 105 games carry values up to
18 million); they are ignored and the last valid clock carries forward (LEARNING.md)."""

Row = dict[str, Any]
_GAME_LIFECYCLE = {"series-started-game", "series-!started-game", "series-ended-game"}
_DRAFT_TYPES = {"team-picked-character", "team-banned-character"}
_NON_CHAMPION_DEATHS = {"team-killed-player", "game-killed-player"}


@dataclass(slots=True)
class BronzeSeries:
    """Bronze rows for one series plus a small reconciliation report (counts only, no rows)."""

    series_id: str
    events: list[Row] = field(default_factory=list)
    player_snapshots: list[Row] = field(default_factory=list)
    draft: list[Row] = field(default_factory=list)
    final_box: list[Row] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


def _get(obj: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _pos(game_state: Any) -> tuple[float | None, float | None]:
    pos = _get(game_state, "position")
    if not isinstance(pos, dict):
        return None, None
    return pos.get("x"), pos.get("y")


_MERGE_BY_ID = {"teams", "players"}


def merge_state(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge a partial GRID state into `base` in place and return it.

    Dicts merge recursively. `teams` and `players` lists merge element-wise by `id`; every other
    list (inventories, objectives, ...) is replaced whole, because GRID sends those lists complete.
    """
    for key, value in patch.items():
        old = base.get(key)
        if isinstance(value, dict) and isinstance(old, dict):
            merge_state(old, value)
        elif key in _MERGE_BY_ID and isinstance(value, list) and isinstance(old, list):
            index = {item.get("id"): item for item in old if isinstance(item, dict)}
            for item in value:
                if isinstance(item, dict) and item.get("id") in index:
                    merge_state(index[item["id"]], item)
                else:
                    old.append(item)
        else:
            base[key] = value
    return base


class _SeriesReducer:
    def __init__(self, series_id: str) -> None:
        self.series_id = series_id
        self.current_game: str | None = None
        self.rolled_back: set[str] = set()
        self.started: set[str] = set()
        self.clock: dict[str, int] = {}
        self.last_game_state: dict[str, dict[str, Any]] = {}
        self.snap_bucket: dict[str, int] = {}
        self.out = BronzeSeries(series_id)
        self.item_names: dict[str, str] = {}
        self.by_event_id: dict[str, int] = {}
        self.purchase_stack: dict[tuple[str, str, str], list[int]] = defaultdict(list)
        self.outside_game = 0
        self.clock_spikes = 0
        self.unmatched_reverts = 0

    # -- event routing -------------------------------------------------------------------

    def _game_for(self, ev: dict[str, Any]) -> str | None:
        etype = ev["type"]
        if etype in _GAME_LIFECYCLE:
            return _get(ev, "target", "id")
        if etype in _DRAFT_TYPES:
            games = _get(ev, "seriesStateDelta", "games") or ()
            if games:
                return games[0].get("id")
        return self.current_game

    def consume(self, env: Envelope, idx: int, ev: dict[str, Any]) -> None:
        etype = ev["type"]
        game_id = self._game_for(ev)
        if etype == "series-started-game":
            self.current_game = game_id
            if game_id:
                self.started.add(game_id)
        elif etype == "series-!started-game" and game_id:
            self.rolled_back.add(game_id)
            if self.current_game == game_id:
                self.current_game = None

        before = _assist_counts(self.last_game_state.get(game_id)) if game_id else {}
        for game in _get(ev, "seriesState", "games") or ():
            if game.get("id"):
                merge_state(self.last_game_state.setdefault(game["id"], {}), game)
        game_state = self.last_game_state.get(game_id) if game_id else None
        if game_state is not None:
            seconds = _get(game_state, "clock", "currentSeconds")
            if isinstance(seconds, int) and 0 <= seconds <= MAX_CLOCK_S:
                self.clock[game_id] = seconds
            elif seconds is not None:
                self.clock_spikes += 1

        assists: list[str] = []
        if etype == "player-killed-player" and game_state is not None:
            after = _assist_counts(game_state)
            assists = sorted(p for p, n in after.items() if n > before.get(p, 0))

        if game_id is None:
            self.outside_game += 1
        else:
            self._emit_event(env, idx, ev, game_id, assists)
            if game_state is not None and game_id == self.current_game:
                self._maybe_snapshot(game_id, game_state)

        if etype == "series-ended-game" and self.current_game == game_id:
            self.current_game = None

    # -- events --------------------------------------------------------------------------

    def _emit_event(
        self, env: Envelope, idx: int, ev: dict[str, Any], game_id: str, assists: list[str]
    ) -> None:
        actor, target = ev.get("actor") or {}, ev.get("target") or {}
        actor_game = _get(actor, "state", "game")
        target_game = _get(target, "state", "game")
        x, y = _pos(actor_game)
        tx, ty = _pos(target_game)
        self._learn_item_names(actor_game)
        target_name = _get(target, "state", "name") or None
        if target.get("type") == "item" and target_name and target.get("id"):
            self.item_names.setdefault(target["id"], target_name)

        row: Row = {
            "series_id": self.series_id,
            "game_id": game_id,
            "seq": env.get("sequenceNumber"),
            "idx": idx,
            "event_id": ev.get("id"),
            "occurred_at": env.get("occurredAt"),
            "clock_s": self.clock.get(game_id, 0),
            "type": ev["type"],
            "actor_type": actor.get("type"),
            "actor_id": actor.get("id"),
            "actor_team_id": _get(actor, "state", "teamId")
            or (actor.get("id") if actor.get("type") == "team" else None),
            "target_type": target.get("type"),
            "target_id": target.get("id"),
            "target_name": target_name,
            "x": x,
            "y": y,
            "in_base": in_fountain(x, y),
            "target_x": tx,
            "target_y": ty,
            "assists": assists,
            "reverted": False,
        }
        row_idx = len(self.out.events)
        self.out.events.append(row)
        if row["event_id"]:
            self.by_event_id[row["event_id"]] = row_idx
        if ev["type"] == "player-purchased-item":
            self.purchase_stack[(game_id, row["actor_id"], row["target_id"])].append(row_idx)
        elif "revertedEventId" in ev:
            self._apply_revert(ev, row, row_idx, game_id)

    def _apply_revert(self, ev: dict[str, Any], row: Row, row_idx: int, game_id: str) -> None:
        row["reverted"] = True
        original = self.by_event_id.get(ev["revertedEventId"])
        if original is None and ev["type"] == "player-!purchased-item":
            stack = self.purchase_stack.get((game_id, row["actor_id"], row["target_id"]), [])
            original = next(
                (i for i in reversed(stack) if not self.out.events[i]["reverted"]), None
            )
        if original is None:
            self.unmatched_reverts += 1
            return
        self.out.events[original]["reverted"] = True

    def _learn_item_names(self, actor_game: Any) -> None:
        for item in _get(actor_game, "inventory", "items") or ():
            if item.get("id") and item.get("name"):
                self.item_names.setdefault(item["id"], item["name"])

    # -- snapshots -----------------------------------------------------------------------

    def _maybe_snapshot(self, game_id: str, game_state: dict[str, Any]) -> None:
        if not game_state.get("started") or game_state.get("finished"):
            return
        clock_s = self.clock.get(game_id, 0)
        bucket = clock_s // SNAPSHOT_STEP_S
        if bucket <= self.snap_bucket.get(game_id, -1):
            return
        self.snap_bucket[game_id] = bucket
        for team in game_state.get("teams") or ():
            for player in team.get("players") or ():
                if not _get(player, "character", "name"):
                    continue  # bench substitute
                x, y = _pos(player)
                self.out.player_snapshots.append(
                    {
                        "game_id": game_id,
                        "clock_s": clock_s,
                        "player_id": player.get("id"),
                        "team_id": team.get("id"),
                        "side": team.get("side"),
                        "champion": _get(player, "character", "name"),
                        "money": player.get("money"),
                        "net_worth": player.get("netWorth"),
                        "total_gold": player.get("totalMoneyEarned"),
                        "xp": player.get("experiencePoints"),
                        "kills": player.get("kills"),
                        "deaths": player.get("deaths"),
                        "assists": player.get("killAssistsGiven"),
                        "alive": player.get("alive"),
                        "x": x,
                        "y": y,
                    }
                )

    # -- finish --------------------------------------------------------------------------

    def finish(self) -> BronzeSeries:
        out = self.out
        keep = (self.started & set(self.last_game_state)) - self.rolled_back
        out.events = [r for r in out.events if r["game_id"] in keep]
        out.player_snapshots = [r for r in out.player_snapshots if r["game_id"] in keep]
        for row in out.events:
            if row["target_type"] == "item" and not row["target_name"]:
                row["target_name"] = self.item_names.get(row["target_id"])
        for game_id in sorted(
            keep, key=lambda g: self.last_game_state[g].get("sequenceNumber") or 0
        ):
            game = self.last_game_state[game_id]
            out.draft.extend(_draft_rows(game_id, game))
            out.final_box.extend(_final_box_rows(self.series_id, game_id, game, self.clock))
        out.report = self._report(keep)
        return out

    def _report(self, keep: set[str]) -> dict[str, Any]:
        players_per_team = Counter(
            (r["game_id"], r["team_id"]) for r in self.out.final_box if r["played"]
        )
        winners = Counter(r["game_id"] for r in self.out.final_box if r["won"] and r["team_id"])
        return {
            "series_id": self.series_id,
            "games": len(keep),
            "rolled_back_games": sorted(self.rolled_back),
            "events_outside_game": self.outside_game,
            "clock_spikes_ignored": self.clock_spikes,
            "unmatched_reverts": self.unmatched_reverts,
            "teams_not_5_players": sorted(
                f"{g}:{t}:{n}" for (g, t), n in players_per_team.items() if n != 5
            ),
            "games_without_one_winner": sorted(
                g
                for g in keep
                if len({r["team_id"] for r in self.out.final_box if r["game_id"] == g and r["won"]})
                != 1
            ),
            "kda_mismatches": kda_mismatches(self.out.events, self.out.final_box),
            "winner_rows": sum(winners.values()),
        }


def _assist_counts(game_state: dict[str, Any] | None) -> dict[str, int]:
    """Running `killAssistsGiven` per player id. A kill's assisters are the players whose count
    rose across that kill event; this is exact by construction against the final snapshot."""
    counts: dict[str, int] = {}
    for team in _get(game_state, "teams") or ():
        for player in team.get("players") or ():
            value = player.get("killAssistsGiven")
            if player.get("id") and isinstance(value, int):
                counts[player["id"]] = value
    return counts


def _draft_rows(game_id: str, game: dict[str, Any]) -> list[Row]:
    rows = []
    for action in game.get("draftActions") or ():
        rows.append(
            {
                "game_id": game_id,
                "seq": action.get("sequenceNumber"),
                "team_id": _get(action, "drafter", "id"),
                "action": action.get("type"),
                "champion": _get(action, "draftable", "name"),
                "champion_id": _get(action, "draftable", "id"),
            }
        )
    rows.sort(key=lambda r: r["seq"] or 0)
    return rows


def _unit_kills(player: dict[str, Any], name: str) -> int | None:
    for unit in player.get("unitKills") or ():
        if unit.get("unitName") == name:
            return unit.get("count")
    return None


def _final_box_rows(
    series_id: str, game_id: str, game: dict[str, Any], clock: dict[str, int]
) -> list[Row]:
    rows = []
    for team in game.get("teams") or ():
        for player in team.get("players") or ():
            rows.append(
                {
                    "series_id": series_id,
                    "game_id": game_id,
                    "game_number": game.get("sequenceNumber"),
                    "duration_s": clock.get(game_id),
                    "team_id": team.get("id"),
                    "team_name": team.get("name"),
                    "side": team.get("side"),
                    "won": bool(team.get("won")),
                    "player_id": player.get("id"),
                    "player_name": player.get("name"),
                    "participation": player.get("participationStatus"),
                    "played": bool(_get(player, "character", "name")),
                    "champion": _get(player, "character", "name"),
                    "kills": player.get("kills"),
                    "deaths": player.get("deaths"),
                    "assists": player.get("killAssistsGiven"),
                    "total_gold": player.get("totalMoneyEarned"),
                    "net_worth": player.get("netWorth"),
                    "xp": player.get("experiencePoints"),
                    "damage_dealt": player.get("damageDealt"),
                    "damage_taken": player.get("damageTaken"),
                    "vision_score": player.get("visionScore"),
                    "minion_kills": _unit_kills(player, "minion"),
                    "neutral_kills": _unit_kills(player, "neutralMinion"),
                }
            )
    return rows


def kda_mismatches(events: list[Row], final_box: list[Row]) -> list[str]:
    """Compare K/D/A replayed from kill events with the final snapshot, per game and player.

    Returns `game:player:stat:replayed:final` strings for every disagreement (empty = reconciled).
    """
    replay: Counter[tuple[str, str, str]] = Counter()
    for row in events:
        if row["type"] in _NON_CHAMPION_DEATHS:
            replay[(row["game_id"], row["target_id"], "deaths")] += 1
        if row["type"] != "player-killed-player":
            continue
        replay[(row["game_id"], row["actor_id"], "kills")] += 1
        replay[(row["game_id"], row["target_id"], "deaths")] += 1
        for assister in row["assists"]:
            replay[(row["game_id"], assister, "assists")] += 1
    out = []
    for box in final_box:
        if not box["played"]:
            continue
        for stat in ("kills", "deaths", "assists"):
            got = replay[(box["game_id"], box["player_id"], stat)]
            want = box[stat] or 0
            if got != want:
                out.append(f"{box['game_id']}:{box['player_id']}:{stat}:{got}:{want}")
    return out


def transform_series(series_id: str, envelopes: Iterable[Envelope]) -> BronzeSeries:
    """Reduce one series' envelopes (in file order) to bronze rows and a report."""
    reducer = _SeriesReducer(series_id)
    for env in envelopes:
        for idx, ev in enumerate(env.get("events") or ()):
            reducer.consume(env, idx, ev)
    return reducer.finish()
