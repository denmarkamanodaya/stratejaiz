"""Player benchmarks (D-119): per player, role and champion, summed end-of-game numbers. Pure.

CS (minions + neutral), gold, total damage (all targets, as GRID records it), damage taken,
vision score, deaths and kill participation ((kills + assists) / team kills), with the minutes
played, so rates per minute are sums / minutes. `player_id` "*" is everyone (the role average);
`champion` "*" is all champions. Plain sums over all games.
"""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.inputs import Silver

SUMS = ("cs", "gold", "damage", "taken", "vision", "deaths", "kp_num", "team_kills", "minutes")


def bench_table(s: Silver) -> pl.DataFrame:
    """player_bench: player x role x champion (with "*" roll-ups) -> games and sums."""
    g = s.games.filter(pl.col("patch").is_not_null()).select("game_id", "duration_s")
    p = s.participants.join(g, on="game_id").filter(pl.col("role").is_not_null())
    team_kills = p.group_by("game_id", "team_id").agg(pl.col("kills").sum().alias("team_kills"))
    p = p.join(team_kills, on=["game_id", "team_id"]).with_columns(
        cs=pl.col("minion_kills") + pl.col("neutral_kills").fill_null(0),  # null = none recorded
        gold=pl.col("total_gold"),
        damage=pl.col("damage_dealt"),
        taken=pl.col("damage_taken"),
        vision=pl.col("vision_score"),
        kp_num=pl.col("kills") + pl.col("assists"),
        minutes=pl.col("duration_s") / 60,
    )
    aggs = [pl.len().alias("games"), *(pl.col(c).sum() for c in SUMS)]
    parts = []
    for player in (True, False):
        for champ in (True, False):
            keys = ["role", *(["player_id"] if player else []), *(["champion"] if champ else [])]
            t = p.group_by(keys).agg(aggs)
            if not player:
                t = t.with_columns(player_id=pl.lit("*"))
            if not champ:
                t = t.with_columns(champion=pl.lit("*"))
            parts.append(t.select("player_id", "role", "champion", "games", *SUMS))
    return pl.concat(parts, how="vertical_relaxed")
