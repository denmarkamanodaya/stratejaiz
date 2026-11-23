"""Bronze table schemas (docs/02-architecture.md, "Key tables"). One source for column types."""

from __future__ import annotations

import polars as pl

STR, INT, FLT, BOOL = pl.String, pl.Int64, pl.Float64, pl.Boolean
Schema = dict[str, pl.DataType | type[pl.DataType]]

EVENTS: Schema = {
    "series_id": STR, "game_id": STR, "seq": INT, "idx": INT, "event_id": STR,
    "occurred_at": STR, "clock_s": INT, "type": STR, "actor_type": STR, "actor_id": STR,
    "actor_team_id": STR, "target_type": STR, "target_id": STR, "target_name": STR,
    "x": FLT, "y": FLT, "in_base": BOOL, "target_x": FLT, "target_y": FLT,
    "assists": pl.List(STR), "reverted": BOOL,
}  # fmt: skip

PLAYER_SNAPSHOTS: Schema = {
    "game_id": STR, "clock_s": INT, "player_id": STR, "team_id": STR, "side": STR,
    "champion": STR, "money": INT, "net_worth": INT, "total_gold": INT, "xp": INT,
    "kills": INT, "deaths": INT, "assists": INT, "alive": BOOL, "x": FLT, "y": FLT,
}  # fmt: skip

DRAFT: Schema = {
    "game_id": STR, "seq": INT, "team_id": STR, "action": STR, "champion": STR,
    "champion_id": STR,
}  # fmt: skip

FINAL_BOX: Schema = {
    "series_id": STR, "game_id": STR, "game_number": INT, "duration_s": INT, "team_id": STR,
    "team_name": STR, "side": STR, "won": BOOL, "player_id": STR, "player_name": STR,
    "participation": STR, "played": BOOL, "champion": STR, "kills": INT, "deaths": INT,
    "assists": INT, "total_gold": INT, "net_worth": INT, "xp": INT, "damage_dealt": INT,
    "damage_taken": INT, "vision_score": FLT, "minion_kills": INT, "neutral_kills": INT,
}  # fmt: skip

TABLES: dict[str, Schema] = {
    "events": EVENTS,
    "player_snapshots": PLAYER_SNAPSHOTS,
    "draft": DRAFT,
    "final_box": FINAL_BOX,
}
