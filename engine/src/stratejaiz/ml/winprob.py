"""M1 win probability (P5 task 2, docs/03-models.md "M1").

Monotonic HistGradientBoostingClassifier, tuned on grouped 5-fold CV (groups = series), then
isotonic calibration fitted on its out-of-fold predictions. Baseline: logistic regression on
gold diff, gold diff x clock and clock.

D-76: the trees are shallow (2-4 leaves) with large leaves and no patch-decay weights. Frames of
one game are highly correlated, so deeper or decay-weighted trees overfit: on the 16.7+ holdout,
decay weights cost 3-5% log loss, and 31-leaf trees lost to the baseline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from stratejaiz.ml.features import FEATURE_NAMES, monotonic_constraints

FOLDS = 5
SEED = 20261123
GRID: tuple[dict[str, Any], ...] = (
    {"learning_rate": 0.1, "max_leaf_nodes": 2, "min_samples_leaf": 3000, "max_iter": 300},
    {"learning_rate": 0.05, "max_leaf_nodes": 4, "min_samples_leaf": 3000, "max_iter": 200},
    {"learning_rate": 0.05, "max_leaf_nodes": 3, "min_samples_leaf": 3000, "max_iter": 300},
)
L2 = 1.0
EPS = 1e-6


def _hgb(params: dict[str, Any]) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        l2_regularization=L2, monotonic_cst=monotonic_constraints(), random_state=SEED, **params
    )


@dataclass
class WinProb:
    """Calibrated M1: `predict(X)` returns P(team wins) for rows in FEATURE_NAMES order."""

    model: HistGradientBoostingClassifier
    calibrator: IsotonicRegression
    params: dict[str, Any]
    names: list[str] = field(default_factory=lambda: list(FEATURE_NAMES))

    def predict(self, x: np.ndarray) -> np.ndarray:
        raw = self.model.predict_proba(x)[:, 1]
        return np.clip(self.calibrator.predict(raw), EPS, 1 - EPS)


def _oof(est: Any, x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> np.ndarray:
    cv = GroupKFold(FOLDS)
    return cross_val_predict(est, x, y, groups=groups, cv=cv, method="predict_proba")[:, 1]


def fit_winprob(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> tuple[WinProb, dict[str, Any]]:
    """Tune on grouped CV, fit on all rows, calibrate on the best config's out-of-fold output."""
    scores = []
    best = None
    for params in GRID:
        oof = _oof(_hgb(params), x, y, groups)
        loss = float(log_loss(y, np.clip(oof, EPS, 1 - EPS)))
        scores.append({"params": params, "cv_log_loss": round(loss, 5)})
        if best is None or loss < best[0]:
            best = (loss, params, oof)
    assert best is not None
    _, params, oof = best
    model = _hgb(params).fit(x, y)
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(oof, y)
    info = {"grid": scores, "chosen": params, "oof": oof}
    return WinProb(model, calibrator, params), info


BASELINE_FEATURES = ("gold_diff", "t")


def baseline_matrix(x: np.ndarray) -> np.ndarray:
    """Gold diff, gold diff x clock (minutes) and clock, from a FEATURE_NAMES matrix."""
    gold = x[:, FEATURE_NAMES.index("gold_diff")]
    t = x[:, FEATURE_NAMES.index("t")] / 60.0
    return np.column_stack([gold, gold * t, t])


def fit_baseline(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> Any:
    """Logistic regression on gold diff x clock (the M1 target to beat by 5%)."""
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    return model.fit(baseline_matrix(x), y, logisticregression__sample_weight=w)


def predict_baseline(model: Any, x: np.ndarray) -> np.ndarray:
    """P(team wins) from the baseline."""
    return np.clip(model.predict_proba(baseline_matrix(x))[:, 1], EPS, 1 - EPS)
