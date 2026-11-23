"""Probability metrics for the eval report: log loss, Brier, AUC, ECE, reliability bins. Pure."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

ECE_BINS = 10
EPS = 1e-6


def ece_and_reliability(
    y: np.ndarray, p: np.ndarray, bins: int = ECE_BINS
) -> tuple[float, list[dict[str, float]]]:
    """Expected calibration error and per-bin (mean predicted, observed rate, n)."""
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    rows, ece = [], 0.0
    for b in range(bins):
        mask = idx == b
        n = int(mask.sum())
        if n == 0:
            continue
        pred, obs = float(p[mask].mean()), float(y[mask].mean())
        ece += n / len(y) * abs(pred - obs)
        rows.append({"bin": b, "mean_pred": round(pred, 4), "observed": round(obs, 4), "n": n})
    return ece, rows


def binary_report(y: np.ndarray, p: np.ndarray) -> dict[str, Any]:
    """Log loss, Brier, AUC and ECE for binary predictions (aggregates only)."""
    p = np.clip(p, EPS, 1 - EPS)
    ece, rel = ece_and_reliability(y, p)
    return {
        "n": len(y),
        "log_loss": round(float(log_loss(y, p, labels=[0, 1])), 5),
        "brier": round(float(brier_score_loss(y, p)), 5),
        "auc": round(float(roc_auc_score(y, p)), 5) if len(np.unique(y)) > 1 else None,
        "ece": round(float(ece), 5),
        "reliability": rel,
    }


def by_bucket(
    y: np.ndarray, p: np.ndarray, t: np.ndarray, width_s: int = 300
) -> list[dict[str, Any]]:
    """Log loss per 5-minute clock bucket."""
    out = []
    for lo in range(0, int(t.max()) + 1, width_s):
        mask = (t >= lo) & (t < lo + width_s)
        if mask.sum() < 50 or len(np.unique(y[mask])) < 2:
            continue
        pm = np.clip(p[mask], EPS, 1 - EPS)
        out.append(
            {
                "from_s": lo,
                "n": int(mask.sum()),
                "log_loss": round(float(log_loss(y[mask], pm, labels=[0, 1])), 5),
            }
        )
    return out
