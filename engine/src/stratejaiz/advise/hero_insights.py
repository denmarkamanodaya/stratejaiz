"""Heroes insights (D-132): champion findings for one opponent, ranked like every story layer.

Kinds (all from the team's own games, all patches; the shared score is effect x n/(n+K)):

- comfort      their record on a champion vs other teams' record on it (moved from Gameplay);
- most_played  share of their games on a champion in a role vs an even spread over their pool;
- best_record  the usage-score pick differs from the most-played one (usage score vs usage score);
- one_trick    the share of their most-played champion in a role vs the league average share;
- pool_depth   distinct champions they used in a role vs the league average (teams with 20+ games);
- banned_vs    how often teams ban a champion against them vs the league ban rate.

Sentences are fixed templates filled with engine numbers (hard rule 3) and read as options (11).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import ROLES, Context
from stratejaiz.advise.insights import LOW_DATA_N, METHOD, SHARE_SCALE, _ev, _insight, pct
from stratejaiz.advise.usage import scored

DEPTH_MIN_GAMES = 20  # teams with fewer games are left out of the league pool-depth average
ROLE_NAME = {"top": "top", "jungle": "jungle", "mid": "mid", "bot": "bot", "support": "support"}

METHOD.update(
    {
        "most_played": "Games they picked the champion in that role, out of all their games; the "
        "baseline is an even spread over every champion they used there.",
        "best_record": "Usage score (Settings): win rate pulled toward the champion's average, "
        "60% weight, plus games played, 40% weight. Shown when it disagrees with most played.",
        "one_trick": "Share of their games in that role on their most-played champion, against "
        "the same share averaged over every team with 20+ games.",
        "pool_depth": "Distinct champions they used in that role, against the average for teams "
        "with 20+ games.",
        "banned_vs": "Share of their games in which the opponent banned the champion, against "
        "how often any team bans it.",
    }
)


def _role_pool(ctx: Context) -> pl.DataFrame:
    """(team, role, champion) games and wins, all patches."""
    return (
        ctx.table("team_role_champions")
        .group_by("team_id", "role", "champion")
        .agg(pl.col("picks").sum().alias("games"), pl.col("wins").sum())
    )


def _team_games(ctx: Context) -> dict[str, int]:
    t = ctx.table("teams")
    return dict(zip(t["team_id"].to_list(), [int(g) for g in t["games"].to_list()], strict=True))


def _with_champion(card: dict[str, Any], champion: str) -> dict[str, Any]:
    card["champion"] = champion
    card["id"] = f"{card['kind']}:{champion}"
    return card


def _most_played(
    ctx: Context, team: str, name: str, k: float, pool: pl.DataFrame, games: int
) -> list[dict[str, Any]]:
    out = []
    mine = pool.filter(pl.col("team_id") == team)
    for role in ROLES:
        r = mine.filter(pl.col("role") == role).sort(["games", "wins"], descending=True)
        if not r.height or not games:
            continue
        top = r.row(0, named=True)
        share = top["games"] / games
        even = (r["games"].sum() / r.height) / games
        rows = [
            [x["champion"], f"{x['wins']}/{x['games']}", pct(x["games"] / games)]
            for x in r.head(6).to_dicts()
        ]
        ev = _ev(
            f"Their {role} picks", ["Champion", "Record", "Share of games"], rows, "most_played"
        )
        out.append(
            _with_champion(
                _insight(
                    "most_played",
                    "them",
                    f"Most played · {ROLE_NAME[role]}",
                    top["champion"],
                    f"{name} pick {top['champion']} in {top['games']} of their {games} games "
                    f"({pct(share)}) in {ROLE_NAME[role]}.",
                    (share, even, f"even spread {pct(even)}", int(top["games"])),
                    k,
                    ev,
                    SHARE_SCALE,
                ),
                top["champion"],
            )
            | {"trials": games}  # the share is out of all their games, not the champion's
        )
    return out


def _best_record(ctx: Context, team: str, name: str, k: float) -> list[dict[str, Any]]:
    rows = scored(ctx, team, None)
    out = []
    for role in ROLES:
        r = [x for x in rows if x["role"] == role]
        if not r:
            continue
        played = sorted(r, key=lambda x: (-x["games"], -x["wins"], -x["score"]))[0]
        best = next((x for x in r if x["games"] >= ctx.settings.usage.min_games), None)
        if not best or best["champion"] == played["champion"]:
            continue
        ev = _ev(
            f"Best record vs most played · {role}",
            ["Champion", "Record", "Usage score"],
            [
                [x["champion"], f"{x['wins']}/{x['games']}", f"{x['score']:.1f}"]
                for x in (best, played)
            ],
            "best_record",
        )
        out.append(
            _with_champion(
                _insight(
                    "best_record",
                    "gold",
                    f"Best record · {ROLE_NAME[role]}",
                    f"{best['wins']}/{best['games']}",
                    f"{best['champion']} is their best record in {ROLE_NAME[role]}, but they pick "
                    f"{played['champion']} most ({played['games']} games).",
                    (
                        best["score"] / 100,
                        played["score"] / 100,
                        f"{played['champion']} {played['score']:.0f}",
                        int(best["games"]),
                    ),
                    k,
                    ev,
                    SHARE_SCALE,
                ),
                best["champion"],
            )
        )
    return out


def _one_trick_and_depth(
    ctx: Context, team: str, name: str, k: float, pool: pl.DataFrame, tg: dict[str, int]
) -> list[dict[str, Any]]:
    per = (
        pool.group_by("team_id", "role")
        .agg(
            pl.col("games").sum().alias("role_games"),
            pl.col("games").max().alias("top_games"),
            pl.len().alias("distinct"),
        )
        .with_columns((pl.col("top_games") / pl.col("role_games")).alias("top_share"))
    )
    eligible = [t for t, g in tg.items() if g >= DEPTH_MIN_GAMES and t != team]
    league = per.filter(pl.col("team_id").is_in(eligible))
    out = []
    for role in ROLES:
        mine = per.filter(pl.col("team_id") == team, pl.col("role") == role)
        lg = league.filter(pl.col("role") == role)
        if not mine.height or not lg.height:
            continue
        m = mine.row(0, named=True)
        avg_share, avg_depth = float(lg["top_share"].mean()), float(lg["distinct"].mean())
        top = (
            pool.filter(pl.col("team_id") == team, pl.col("role") == role)
            .sort(["games", "wins"], descending=True)
            .row(0, named=True)
        )
        ev = _ev(
            f"Their {role} pool",
            ["Measure", name, "League"],
            [
                ["Most-played share", pct(m["top_share"]), pct(avg_share)],
                ["Distinct champions", str(m["distinct"]), f"{avg_depth:.1f}"],
            ],
            "one_trick",
        )
        if m["top_share"] > avg_share:
            out.append(
                _with_champion(
                    _insight(
                        "one_trick",
                        "them",
                        f"One-trick risk · {ROLE_NAME[role]}",
                        pct(m["top_share"]),
                        f"Their {ROLE_NAME[role]} plays {top['champion']} in "
                        f"{pct(m['top_share'])} of their {ROLE_NAME[role]} games "
                        f"(league {pct(avg_share)}).",
                        (
                            m["top_share"],
                            avg_share,
                            f"league {pct(avg_share)}",
                            int(m["role_games"]),
                        ),
                        k,
                        ev,
                        SHARE_SCALE,
                    ),
                    top["champion"],
                )
            )
        ev2 = {**ev, "method": METHOD["pool_depth"]}
        out.append(
            _with_champion(
                _insight(
                    "pool_depth",
                    "gold" if m["distinct"] > avg_depth else "them",
                    f"Pool depth · {ROLE_NAME[role]}",
                    f"{m['distinct']} champions",
                    f"Their {ROLE_NAME[role]} used {m['distinct']} champions "
                    f"(league {avg_depth:.1f}).",
                    (
                        float(m["distinct"]),
                        avg_depth,
                        f"league {avg_depth:.1f}",
                        int(m["role_games"]),
                    ),
                    k,
                    ev2,
                    None,
                ),
                top["champion"],
            )
        )
    return out


def _banned_vs(
    ctx: Context, team: str, name: str, k: float, tg: dict[str, int]
) -> list[dict[str, Any]]:
    stats = (
        ctx.table("team_champion_stats")
        .group_by("team_id", "champion")
        .agg(pl.col("bans_against").sum(), pl.col("bans_by_team").sum())
    )
    games = tg.get(team, 0)
    if not games:
        return []
    league_games = sum(tg.values()) or 1
    league = stats.group_by("champion").agg(pl.col("bans_by_team").sum().alias("all_bans"))
    mine = (
        stats.filter(pl.col("team_id") == team)
        .join(league, on="champion")
        .with_columns(
            (pl.col("bans_against") / games).alias("share"),
            (pl.col("all_bans") / league_games).alias("league"),
        )
        .sort("share", descending=True)
        .head(3)
    )
    out = []
    rows = [
        [r["champion"], str(r["bans_against"]), pct(r["share"]), pct(r["league"])]
        for r in mine.to_dicts()
    ]
    ev = _ev(f"Banned against {name}", ["Champion", "Bans", "Share", "League"], rows, "banned_vs")
    for r in mine.to_dicts():
        if r["bans_against"] == 0:
            continue
        out.append(
            _with_champion(
                _insight(
                    "banned_vs",
                    "gold",
                    "Banned against them",
                    r["champion"],
                    f"Teams ban {r['champion']} against {name} in {pct(r['share'])} of games "
                    f"(league {pct(r['league'])}).",
                    (r["share"], r["league"], f"league {pct(r['league'])}", games),
                    k,
                    ev,
                    SHARE_SCALE,
                ),
                r["champion"],
            )
        )
    return out


def hero_cards(
    ctx: Context, team: str, name: str, k: float, comfort: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Every heroes card for `team` (comfort cards are built by insights._comfort and passed in)."""
    pool = _role_pool(ctx)
    tg = _team_games(ctx)
    games = tg.get(team, 0)
    return (
        comfort
        + _most_played(ctx, team, name, k, pool, games)
        + _best_record(ctx, team, name, k)
        + _one_trick_and_depth(ctx, team, name, k, pool, tg)
        + _banned_vs(ctx, team, name, k, tg)
    )


__all__ = ["LOW_DATA_N", "hero_cards"]
