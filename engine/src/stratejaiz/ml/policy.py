"""M7 policy for any team: P(primary macro action in the next 3 min | state, team) (P5 task 7).

Multinomial logistic regression on the standardised state plus a one-hot team column. The team
columns are scaled down (`team_scale`, chosen by grouped CV), which is a heavier L2 penalty on
them, so a team with few games stays near the league-wide policy (D-80). The league model
(state only) is the baseline to beat on the holdout. A Dirichlet table over coarse state buckets
mirrors the policy for instant per-game updates (Turnaround, docs/08-turnaround.md).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from stratejaiz.ml.actions import ACTIONS

C_TEAM = 0.1
MAX_ITER = 500
TEAM_SCALE_GRID = (0.05, 0.1, 0.3)
CV_FOLDS = 3
GOLD_EDGES = (-2000, -500, 500, 2000)
CLOCK_BUCKET_S = 300
MAX_CLOCK_BUCKET = 7
EPS = 1e-6


@dataclass
class Policy:
    """Fitted M7: state standardisation, team columns and the multinomial model."""

    mean: np.ndarray
    std: np.ndarray
    teams: dict[str, int]
    model: LogisticRegression
    team_scale: float = 1.0

    def design(self, x: np.ndarray, team_ids: list[str]) -> np.ndarray:
        z = (x - self.mean) / self.std
        onehot = np.zeros((len(x), len(self.teams)))
        for row, team in enumerate(team_ids):
            if (j := self.teams.get(team)) is not None:
                onehot[row, j] = self.team_scale
        return np.hstack([z, onehot])

    def predict(self, x: np.ndarray, team_ids: list[str]) -> np.ndarray:
        """(n, len(ACTIONS)) probabilities in ACTIONS order (unseen teams = league policy)."""
        proba = self.model.predict_proba(self.design(x, team_ids))
        out = np.full((len(x), len(ACTIONS)), EPS)
        for j, cls in enumerate(self.model.classes_):
            out[:, int(cls)] = proba[:, j]
        return out / out.sum(axis=1, keepdims=True)


def action_codes(primary: pl.Series) -> np.ndarray:
    """Primary action names -> integer codes (ACTIONS order)."""
    lookup = {a: i for i, a in enumerate(ACTIONS)}
    return np.array([lookup[a] for a in primary.to_list()])


def fit_policy(
    x: np.ndarray,
    y: np.ndarray,
    team_ids: list[str],
    with_teams: bool,
    team_scale: float = 1.0,
    c: float = C_TEAM,
) -> Policy:
    """Fit the team-aware policy (`with_teams`) or the league-wide baseline."""
    mean, std = x.mean(axis=0), x.std(axis=0)
    std[std == 0] = 1.0
    teams = {t: i for i, t in enumerate(sorted(set(team_ids)))} if with_teams else {}
    pol = Policy(mean, std, teams, LogisticRegression(C=c, max_iter=MAX_ITER), team_scale)
    pol.model.fit(pol.design(x, team_ids), y)
    return pol


def choose_team_scale(
    x: np.ndarray, y: np.ndarray, team_ids: list[str], groups: np.ndarray
) -> tuple[float, list[dict]]:
    """Team-column scale with the lowest grouped-CV log loss."""
    scores = []
    for scale in TEAM_SCALE_GRID:
        losses = []
        for tr, va in GroupKFold(CV_FOLDS).split(x, y, groups):
            pol = fit_policy(x[tr], y[tr], [team_ids[i] for i in tr], True, scale)
            losses.append(multiclass_log_loss(y[va], pol.predict(x[va], [team_ids[i] for i in va])))
        scores.append({"team_scale": scale, "cv_log_loss": round(float(np.mean(losses)), 5)})
    best = min(scores, key=lambda s: s["cv_log_loss"])
    return float(best["team_scale"]), scores


def multiclass_log_loss(y: np.ndarray, proba: np.ndarray) -> float:
    """Mean negative log probability of the observed action."""
    return float(-np.mean(np.log(np.clip(proba[np.arange(len(y)), y], EPS, 1.0))))


def dirichlet_table(states: pl.DataFrame, primary: pl.Series) -> pl.DataFrame:
    """Counts per team x clock bucket x gold bucket x action (plus team '*' = league)."""
    gold = pl.col("gold_diff")
    gb = pl.lit(0)
    for edge in GOLD_EDGES:
        gb = gb + (gold >= edge).cast(pl.Int32)
    frame = states.select(
        "team_id",
        (pl.col("t") // CLOCK_BUCKET_S).clip(0, MAX_CLOCK_BUCKET).alias("clock_bucket"),
        gb.alias("gold_bucket"),
    ).with_columns(action=primary)
    team = frame.group_by("team_id", "clock_bucket", "gold_bucket", "action").len("n")
    league = (
        frame.group_by("clock_bucket", "gold_bucket", "action")
        .len("n")
        .with_columns(team_id=pl.lit("*"))
    )
    return pl.concat([team, league.select(team.columns)]).sort(
        "team_id", "clock_bucket", "gold_bucket", "action"
    )
