"""M2 lane matchup (P5 task 3, docs/03-models.md "M2").

One observation per lane per game, seen from the blue player: my champion x role (+1), enemy
champion x role (-1), and an antisymmetric matchup column for pairs seen often enough. L2
logistic regression on the game result and ridge on GD15; the intercept carries side advantage.
The P4 shrunk table is the competitor on the holdout; the winner is served (D-77).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss
from sklearn.model_selection import GroupKFold

MIN_PAIR_GAMES = 3
C_GRID = (0.003, 0.01, 0.03, 0.1)
RIDGE_ALPHA = 10.0
FOLDS = 5
EPS = 1e-6


def lanes(participants: pl.DataFrame, games: pl.DataFrame, frames: pl.DataFrame) -> pl.DataFrame:
    """One row per lane per game (blue perspective): role, champion, enemy, won, gd15, keys."""
    g = games.select("game_id", "series_id", "patch", "blue_team_id", "winner_team_id")
    p = participants.join(g, on="game_id").filter(pl.col("patch").is_not_null())
    gold = frames.filter(pl.col("t") == 900).select("game_id", "player_id", "total_gold")
    p = p.join(gold, on=["game_id", "player_id"], how="left")
    blue = p.filter(pl.col("team_id") == pl.col("blue_team_id"))
    red = p.filter(pl.col("team_id") != pl.col("blue_team_id")).select(
        "game_id", "role", pl.col("champion").alias("enemy"), pl.col("total_gold").alias("e_gold")
    )
    return blue.join(red, on=["game_id", "role"]).select(
        "game_id",
        "series_id",
        "patch",
        "role",
        "champion",
        "enemy",
        (pl.col("team_id") == pl.col("winner_team_id")).cast(pl.Int8).alias("won"),
        (pl.col("total_gold") - pl.col("e_gold")).alias("gd15"),
    )


@dataclass
class MatchupModel:
    """Fitted M2: column index maps plus the logistic (win) and ridge (GD15) models."""

    main_index: dict[str, int]
    pair_index: dict[str, int]
    win: LogisticRegression
    gd15: Ridge
    c: float

    def design(self, frame: pl.DataFrame) -> np.ndarray:
        """Design matrix for (role, champion, enemy) rows; unseen champions get zeros."""
        return _design(frame, self.main_index, self.pair_index)

    def predict_win(self, frame: pl.DataFrame) -> np.ndarray:
        """P(the `champion` side wins), blue perspective."""
        return np.clip(self.win.predict_proba(self.design(frame))[:, 1], EPS, 1 - EPS)

    def predict_gd15(self, frame: pl.DataFrame) -> np.ndarray:
        """Expected gold difference at 15:00 for the `champion` side."""
        return self.gd15.predict(self.design(frame))


def _key(role: str, champ: str) -> str:
    return f"{role}|{champ}"


def _pair_key(role: str, a: str, b: str) -> tuple[str, int]:
    lo, hi = sorted((a, b))
    return f"{role}|{lo}|{hi}", 1 if a == lo else -1


def _indices(frame: pl.DataFrame) -> tuple[dict[str, int], dict[str, int]]:
    mains = sorted(
        {_key(r, c) for r, c in frame.select("role", "champion").iter_rows()}
        | {_key(r, e) for r, e in frame.select("role", "enemy").iter_rows()}
    )
    counts: dict[str, int] = {}
    for r, c, e in frame.select("role", "champion", "enemy").iter_rows():
        key, _ = _pair_key(r, c, e)
        counts[key] = counts.get(key, 0) + 1
    pairs = sorted(k for k, n in counts.items() if n >= MIN_PAIR_GAMES)
    main_index = {k: i for i, k in enumerate(mains)}
    pair_index = {k: len(mains) + i for i, k in enumerate(pairs)}
    return main_index, pair_index


def _design(
    frame: pl.DataFrame, main_index: dict[str, int], pair_index: dict[str, int]
) -> np.ndarray:
    x = np.zeros((frame.height, len(main_index) + len(pair_index)))
    for row, (r, c, e) in enumerate(frame.select("role", "champion", "enemy").iter_rows()):
        if (i := main_index.get(_key(r, c))) is not None:
            x[row, i] += 1.0
        if (j := main_index.get(_key(r, e))) is not None:
            x[row, j] -= 1.0
        key, sign = _pair_key(r, c, e)
        if (k := pair_index.get(key)) is not None:
            x[row, k] = sign
    return x


def _choose_c(
    x: np.ndarray, y: np.ndarray, w: np.ndarray, groups: np.ndarray
) -> tuple[float, list[dict]]:
    scores = []
    for c in C_GRID:
        losses = []
        for tr, va in GroupKFold(FOLDS).split(x, y, groups):
            m = LogisticRegression(C=c, max_iter=2000).fit(x[tr], y[tr], sample_weight=w[tr])
            losses.append(
                log_loss(y[va], np.clip(m.predict_proba(x[va])[:, 1], EPS, 1 - EPS), labels=[0, 1])
            )
        scores.append({"C": c, "cv_log_loss": round(float(np.mean(losses)), 5)})
    best = min(scores, key=lambda s: s["cv_log_loss"])
    return float(best["C"]), scores


def fit_matchup(train: pl.DataFrame, w: np.ndarray) -> tuple[MatchupModel, dict]:
    """Choose C on grouped CV, then fit the win logistic and the GD15 ridge on all of `train`."""
    main_index, pair_index = _indices(train)
    x = _design(train, main_index, pair_index)
    y = train["won"].to_numpy()
    c, grid = _choose_c(x, y, w, train["series_id"].to_numpy())
    win = LogisticRegression(C=c, max_iter=2000).fit(x, y, sample_weight=w)
    has_gd = train["gd15"].is_not_null().to_numpy()
    gd = Ridge(alpha=RIDGE_ALPHA).fit(
        x[has_gd], train["gd15"].to_numpy()[has_gd], sample_weight=w[has_gd]
    )
    info = {"C": c, "grid": grid, "main_effects": len(main_index), "pair_terms": len(pair_index)}
    return MatchupModel(main_index, pair_index, win, gd, c), info


def table_predict(
    lanes_df: pl.DataFrame, matchups: pl.DataFrame, baseline: pl.DataFrame
) -> np.ndarray:
    """The P4 competitor: matchup `wr_shrunk`, else the champion's role WR, else 50%."""
    m = matchups.select("role", "champion", "enemy", pl.col("wr_shrunk").alias("p_pair"))
    b = baseline.select("role", "champion", pl.col("wr_shrunk").alias("p_base"))
    joined = lanes_df.join(m, on=["role", "champion", "enemy"], how="left").join(
        b, on=["role", "champion"], how="left"
    )
    p = joined.select(pl.coalesce("p_pair", "p_base", pl.lit(0.5)))
    return np.clip(p.to_series().to_numpy(), EPS, 1 - EPS)
