"""Shared statistics rules for every gold table (P4 "Common rules"). Pure Polars.

- Sufficient statistics: every table is stored as additive columns (counts, weighted-ready sums,
  histogram counts) keyed by its grain plus `patch`. `merge` adds two snapshots; derived values
  (rates, means, quantiles, intervals) are computed by `finalise_*` on read.
- Patch weighting: w = 0.5 ** (patch distance / 3); `n` = raw games, `n_eff` = sum of weights.
- Shrinkage: beta-binomial toward a prior rate with prior strength K_PRIOR (D-14).
- Every finalised row carries `n`, `n_eff` and `low_data = n < 10` (CLAUDE.md rule 4).
"""

from __future__ import annotations

from collections.abc import Sequence

import polars as pl

HALF_LIFE_PATCHES = 3.0
LOW_DATA_N = 10
K_PRIOR = 10.0  # prior strength in games (D-14, D-72)
Z80 = 1.2816  # two-sided 80% normal quantile
PATCHES_PER_SEASON = 24


def patch_ordinal(patch: pl.Expr) -> pl.Expr:
    """'15.10' -> 15 * 24 + 10, so 15.24 -> 16.1 is a distance of 1."""
    parts = patch.str.split(".")
    season = parts.list.get(0, null_on_oob=True).cast(pl.Int64)
    minor = parts.list.get(1, null_on_oob=True).cast(pl.Int64)
    return season * PATCHES_PER_SEASON + minor


def patch_weights(patches: Sequence[str], ref_patch: str) -> pl.DataFrame:
    """Weight per patch relative to `ref_patch` (the newest patch in the window)."""
    frame = pl.DataFrame({"patch": list(patches)}, schema={"patch": pl.String})
    ref = pl.DataFrame({"p": [ref_patch]}).select(patch_ordinal(pl.col("p"))).item()
    distance = (pl.lit(ref) - patch_ordinal(pl.col("patch"))).abs().cast(pl.Float64)
    return frame.with_columns(w=pl.lit(0.5).pow(distance / HALF_LIFE_PATCHES))


def entity_weights(presence: pl.DataFrame, entity: str) -> pl.DataFrame:
    """Per-entity patch weights: distance from that team's or player's own newest patch (D-74).

    `presence` holds (`entity`, `patch`) pairs. A team that last played on 15.18 is weighted
    from 15.18, so its habits are not wiped out by the global reference patch.
    """
    pairs = presence.select(entity, "patch").unique().with_columns(o=patch_ordinal(pl.col("patch")))
    distance = (pl.col("o").max().over(entity) - pl.col("o")).cast(pl.Float64)
    return pairs.with_columns(w=pl.lit(0.5).pow(distance / HALF_LIFE_PATCHES)).drop("o")


def merge(a: pl.DataFrame, b: pl.DataFrame, keys: Sequence[str]) -> pl.DataFrame:
    """Add two sufficient-statistic snapshots of one table (every non-key column is additive)."""
    both = pl.concat([a, b], how="diagonal_relaxed")
    value_cols = [c for c in both.columns if c not in keys]
    return both.group_by(list(keys)).agg(pl.col(c).sum() for c in value_cols).sort(list(keys))


def weighted(suff: pl.DataFrame, weights: pl.DataFrame, keys: Sequence[str]) -> pl.DataFrame:
    """Collapse `patch` (and any key not listed): raw sums go to `<col>`, weighted to `<col>_eff`.

    Only numeric columns are summed; other non-key columns (e.g. `champion` when collapsing to
    role level) are dropped. `weights` joins on every column except `w` (`patch`, plus the
    entity for `entity_weights`). Rows without a weight (outside the window) are dropped.
    """
    on_cols = {c for c in weights.columns if c != "w"}
    value_cols = [
        c for c, dtype in suff.schema.items() if c not in {*keys, *on_cols} and dtype.is_numeric()
    ]
    on = [c for c in weights.columns if c != "w"]
    joined = suff.join(weights, on=on, how="inner")
    return joined.group_by(list(keys)).agg(
        *(pl.col(c).sum() for c in value_cols),
        *((pl.col(c) * pl.col("w")).sum().alias(f"{c}_eff") for c in value_cols),
    )


def shrunk_rate(wins: pl.Expr, n: pl.Expr, prior: pl.Expr, k: float = K_PRIOR) -> pl.Expr:
    """Posterior mean of a beta-binomial rate with prior mean `prior` and strength `k`."""
    return (wins + k * prior) / (n + k)


def ci80(wins: pl.Expr, n: pl.Expr, prior: pl.Expr, k: float = K_PRIOR) -> tuple[pl.Expr, pl.Expr]:
    """80% interval of the shrunk rate (normal approximation of the Beta posterior)."""
    a = wins + k * prior
    b = n - wins + k * (1 - prior)
    mean = a / (a + b)
    sd = (a * b / ((a + b) ** 2 * (a + b + 1))).sqrt()
    return (mean - Z80 * sd).clip(0, 1), (mean + Z80 * sd).clip(0, 1)


def low_data(n: pl.Expr) -> pl.Expr:
    """`low data` flag: fewer than 10 raw games."""
    return n < LOW_DATA_N


def hist_quantiles(
    hist: pl.DataFrame,
    keys: Sequence[str],
    width: float,
    quantiles: Sequence[float] = (0.25, 0.5, 0.75),
    weight: str = "n_eff",
    discrete: bool = False,
) -> pl.DataFrame:
    """Quantiles from a fixed-bin histogram (`bin` = lower edge index, value = bin * width).

    Continuous values (clocks, gold): linear interpolation inside the bin holding the quantile.
    `discrete=True` is for whole-number values stored one per bin (level, items owned): the
    quantile is the value of the first bin whose cumulative weight reaches it, so a column where
    every player is level 1 has p50 = 1, not 1.5. Returns one row per key with `p25`, `p50`,
    `p75` (names follow the quantiles) plus the summed raw `n` and `n_eff`.
    """
    keys = list(keys)
    ordered = hist.sort([*keys, "bin"]).with_columns(
        cum=pl.col(weight).cum_sum().over(keys),
        total=pl.col(weight).sum().over(keys),
    )
    out = ordered.group_by(keys).agg(pl.col("n").sum(), pl.col(weight).sum().alias("n_eff_sum"))
    for q in quantiles:
        target = pl.col("total") * q
        hit = (
            ordered.filter(pl.col("cum") >= target)
            .group_by(keys)
            .agg(
                pl.col("bin").first(),
                pl.col("cum").first(),
                pl.col(weight).first().alias("mass"),
                pl.col("total").first(),
            )
        )
        inside = 1 - (pl.col("cum") - pl.col("total") * q) / pl.col("mass")
        value = (pl.col("bin") if discrete else pl.col("bin") + inside) * width
        out = out.join(hit.select(*keys, value.alias(f"p{round(q * 100)}")), on=keys, how="left")
    return out.rename({"n_eff_sum": "n_eff"})


def with_latest_names(
    frame: pl.DataFrame,
    suff: pl.DataFrame,
    id_col: str = "player_id",
    name_col: str = "player_name",
) -> pl.DataFrame:
    """`frame` (grouped by `id_col`) with each id's name on its newest patch in `suff`, placed
    right after the id, so a renamed player stays one row (audit L13).

    Ties within one patch take the last name in sort order, so the result is deterministic.
    """
    names = (
        suff.select(id_col, name_col, o=patch_ordinal(pl.col("patch")))
        .sort("o", name_col)
        .group_by(id_col)
        .agg(pl.col(name_col).last())
    )
    cols = frame.columns
    at = cols.index(id_col) + 1
    named = frame.join(names, on=id_col, how="left")
    return named.select(*cols[:at], name_col, *cols[at:])


def to_bin(value: pl.Expr, width: float) -> pl.Expr:
    """Histogram bin index (lower edge = bin * width)."""
    return (value / width).floor().cast(pl.Int64)
