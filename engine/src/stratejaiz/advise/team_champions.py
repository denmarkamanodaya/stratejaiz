"""Team-by-champion records: who picks a champion and how well (D-101). Pure.

A team's win rate on a champion is shrunk toward the champion's overall win rate over the same
patches (`stats.core.shrunk_rate`, K from Settings, default 10 games), so a 5-0 record doesn't
read as 100%. `edge` is the shrunk rate minus that average: how much better this team does on it
than everyone else. With a patch filter that average is itself pulled toward the champion's
all-patch rate by the same K, so one game on a patch never makes the prior 0 or 1 (audit L5);
`role_base_rates` does the same per role for the usage score.
These are "what pros did and how often it worked", not causes (hard rule 4).
"""

from __future__ import annotations

from typing import Any

import polars as pl

from stratejaiz.advise.context import AdviceError, Context, cache_key, memo
from stratejaiz.stats.core import shrunk_rate

LOW_DATA_N = 10
MIN_SIGNATURE_PICKS = 3
SIGNATURE_CAP = 20  # games beyond this don't add more weight to a signature
TOP_SIGNATURES = 8


def _window(frame: pl.DataFrame, patch: str | None) -> pl.DataFrame:
    return frame if patch is None else frame.filter(pl.col("patch") == patch)


def _pulled(frame: pl.DataFrame, k: float) -> pl.DataFrame:
    """Win rate over the window (`all_picks`, `all_wins`) pulled toward the all-patch rate
    (`overall`, 0.5 when unknown) by K games; with no patch filter the two rates coincide."""
    return frame.with_columns(pl.col("overall").fill_null(0.5)).with_columns(
        base_wr=pl.when(pl.col("all_picks") + k > 0)
        .then(shrunk_rate(pl.col("all_wins"), pl.col("all_picks"), pl.col("overall"), k))
        .otherwise(pl.col("overall"))
    )


def _rates(frame: pl.DataFrame, keys: list[str], games: str) -> pl.DataFrame:
    return frame.group_by(keys).agg(
        pl.col(games).sum().alias("all_picks"), pl.col("wins").sum().alias("all_wins")
    )


def _base_rates(ctx: Context, patch: str | None) -> pl.DataFrame:
    """Each champion's win rate over the patch window (the shrinkage prior), pulled toward its
    all-patch rate (see the module doc)."""
    stats = ctx.table("champion_stats")
    overall = _rates(stats, ["champion"], "picks").select(
        "champion", (pl.col("all_wins") / pl.col("all_picks")).alias("overall")
    )
    window = _rates(_window(stats, patch), ["champion"], "picks")
    k = ctx.settings.usage.prior_games
    return _pulled(window.join(overall, on="champion", how="left"), k)


def role_base_rates(ctx: Context, patch: str | None) -> pl.DataFrame:
    """Each (champion, role) win rate over the patch window, pulled toward its all-patch rate in
    that role: the usage score's prior (audit L5). Raw counts, so no patch weighting."""
    trc = ctx.table("team_role_champions")
    keys = ["champion", "role"]
    overall = _rates(trc, keys, "picks").select(
        *keys,
        pl.when(pl.col("all_picks") > 0)
        .then(pl.col("all_wins") / pl.col("all_picks"))
        .alias("overall"),
    )
    window = _rates(_window(trc, patch), keys, "picks")
    k = ctx.settings.usage.prior_games
    return _pulled(window.join(overall, on=keys, how="left"), k)


def team_records(ctx: Context, patch: str | None = None) -> pl.DataFrame:
    """Every (team, champion) with picks: picks, wins, win rate, shrunk rate, base rate, edge."""
    return memo(ctx, cache_key("team_records", patch), lambda: _team_records(ctx, patch))


def _team_records(ctx: Context, patch: str | None) -> pl.DataFrame:
    rows = (
        _window(ctx.table("team_champion_stats"), patch)
        .group_by("team_id", "champion")
        .agg(pl.col("picks", "wins", "bans_by_team", "bans_against").sum())
        .filter(pl.col("picks") > 0)
        .join(_base_rates(ctx, patch).select("champion", "base_wr"), on="champion", how="left")
        .with_columns(pl.col("base_wr").fill_null(0.5))
    )
    k = ctx.settings.usage.prior_games  # central setting (D-108); default 10 games
    shrunk = shrunk_rate(pl.col("wins"), pl.col("picks"), pl.col("base_wr"), k)
    return rows.with_columns(
        win_rate=pl.col("wins") / pl.col("picks"),
        shrunk_wr=shrunk,
        edge=shrunk - pl.col("base_wr"),
        low_data=pl.col("picks") < LOW_DATA_N,
    )


def _row(r: dict[str, Any], ctx: Context) -> dict[str, Any]:
    return {
        "team_id": r["team_id"],
        "team": ctx.team_names.get(r["team_id"], r["team_id"]),
        "champion": r["champion"],
        "picks": int(r["picks"]),
        "wins": int(r["wins"]),
        "win_rate": round(float(r["win_rate"]), 4),
        "shrunk_wr": round(float(r["shrunk_wr"]), 4),
        "base_wr": round(float(r["base_wr"]), 4),
        "edge": round(float(r["edge"]), 4),
        "bans_against": int(r["bans_against"]),
        "n": int(r["picks"]),
        "low_data": bool(r["low_data"]),
    }


def signature_picks(
    ctx: Context, team_id: str, locked: set[str], *, drop_locked: bool, patch: str | None = None
) -> list[dict[str, Any]]:
    """The team's champions with the biggest edge (3+ games), weighted by how often they pick it.

    Supported rows (10+ games) come before low-data rows. Fearless-locked champions are dropped
    for draft suggestions and marked `locked` elsewhere.
    """
    recs = team_records(ctx, patch).filter(
        pl.col("team_id") == team_id, pl.col("picks") >= MIN_SIGNATURE_PICKS
    )
    if drop_locked and locked:
        recs = recs.filter(~pl.col("champion").is_in(sorted(locked)))
    recs = recs.with_columns(
        weight=pl.col("edge") * pl.min_horizontal(pl.col("picks"), pl.lit(SIGNATURE_CAP))
    ).sort(["low_data", "weight"], descending=[False, True])
    out = []
    for r in recs.head(TOP_SIGNATURES).to_dicts():
        row = _row(r, ctx)
        row["locked"] = r["champion"] in locked
        out.append(row)
    return out


def teams_on_champion(ctx: Context, champion: str, patch: str | None = None) -> dict[str, Any]:
    """Every team that picked `champion` in the window, most picks first, with its record."""
    ctx.check_champion(champion)
    recs = team_records(ctx, patch).filter(pl.col("champion") == champion)
    if patch is not None and recs.is_empty():
        known = ctx.table("patch_games")["patch"].to_list()
        if patch not in known:
            raise AdviceError("UNKNOWN_PATCH", f"no games on patch {patch}")
    base = _base_rates(ctx, patch).filter(pl.col("champion") == champion)
    rows = [_row(r, ctx) for r in recs.sort(["picks", "wins"], descending=True).to_dicts()]
    return {
        "champion": champion,
        "patch": patch,
        "games": int(base["all_picks"][0]) if base.height else 0,
        "base_wr": round(float(base["base_wr"][0]), 4) if base.height else None,
        "rows": rows,
    }
