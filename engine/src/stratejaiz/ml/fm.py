"""M5 comp-aware win probability: a factorization machine in numpy (P5 task 6, D-24).

The game state enters as a fixed offset: M1's out-of-fold logit. The FM itself learns only the
comp: one-hot champion x role for our 5 and their 5 champions, plus champion x role x clock
bucket terms for scaling. Pairwise interactions are dot products of k = 8 embeddings, so unseen
pairs borrow strength from similar champions. Each game counts once (frame weight = 1 / frames
in that team-game); logistic loss, L2, Adam, early stopping on a grouped validation split, then
isotonic calibration on that split. Served only if it beats M1 on the holdout (D-79).

D-79: a first version with the state features inside the FM memorised each game's unique comp
(65 frames per game) and lost badly to M1; the offset design fixes that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from sklearn.isotonic import IsotonicRegression

K = 8
LR = 0.005
L2_GRID = (3e-3, 1e-2, 3e-2)  # chosen on the grouped validation split, never on the holdout
BATCH = 4096
MAX_EPOCHS = 30
PATIENCE = 3
SEED = 20261123
CLOCK_BUCKET_S = 600
CLOCK_BUCKETS = 4  # 0-10, 10-20, 20-30, 30+ minutes
EPS = 1e-6


def comps(participants: pl.DataFrame) -> pl.DataFrame:
    """Per game x team: the five `champion|role` keys."""
    return participants.group_by("game_id", "team_id").agg(
        pl.format("{}|{}", "champion", "role").sort().alias("comp")
    )


@dataclass
class Encoder:
    """Maps a state matrix + comps + clock to fixed-width (index, value) arrays."""

    dense_mean: np.ndarray
    dense_std: np.ndarray
    vocab: dict[str, int] = field(default_factory=dict)

    @property
    def dense(self) -> int:
        return len(self.dense_mean)

    @property
    def size(self) -> int:
        # dense block + own champ + enemy champ + own champ x bucket + enemy champ x bucket
        return self.dense + len(self.vocab) * (2 + 2 * CLOCK_BUCKETS)

    def encode(
        self, x: np.ndarray, own: list[list[str]], enemy: list[list[str]], t: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        n, d, v = len(x), self.dense, len(self.vocab)
        bucket = np.minimum(t // CLOCK_BUCKET_S, CLOCK_BUCKETS - 1).astype(np.int64)
        idx = np.zeros((n, d + 20), dtype=np.int64)
        val = np.zeros((n, d + 20), dtype=np.float32)
        idx[:, :d] = np.arange(d)
        val[:, :d] = (x - self.dense_mean) / self.dense_std
        for row in range(n):
            for slot, (comp, block) in enumerate(((own[row], 0), (enemy[row], 1))):
                for j, key in enumerate(comp[:5]):
                    c = self.vocab.get(key)
                    if c is None:
                        continue
                    base = d + slot * 5 * 2 + j * 2
                    idx[row, base] = d + block * v + c
                    val[row, base] = 1.0
                    idx[row, base + 1] = d + 2 * v + (block * CLOCK_BUCKETS + bucket[row]) * v + c
                    val[row, base + 1] = 1.0
        return idx, val


def build_encoder(x: np.ndarray, own: list[list[str]], enemy: list[list[str]]) -> Encoder:
    """Standardisation stats and the champion|role vocabulary from training rows."""
    mean, std = x.mean(axis=0), x.std(axis=0)
    std[std == 0] = 1.0
    keys = sorted({k for comp in own + enemy for k in comp})
    return Encoder(mean, std, {k: i for i, k in enumerate(keys)})


@dataclass
class FM:
    """Factorization machine parameters: bias, linear weights, embeddings."""

    w0: float
    w: np.ndarray
    v: np.ndarray

    def comp_logit(self, idx: np.ndarray, val: np.ndarray) -> np.ndarray:
        """The comp's contribution to the logit (bias + linear + pairwise)."""
        vx = self.v[idx] * val[..., None]
        s = vx.sum(axis=1)
        pair = 0.5 * (s**2 - (vx**2).sum(axis=1)).sum(axis=1)
        return self.w0 + (self.w[idx] * val).sum(axis=1) + pair

    def predict(self, idx: np.ndarray, val: np.ndarray, offset: np.ndarray) -> np.ndarray:
        """P(win) = sigmoid(state offset + comp logit), uncalibrated."""
        out = np.empty(len(idx))
        step = BATCH * 4
        for lo in range(0, len(idx), step):
            z = offset[lo : lo + step] + self.comp_logit(idx[lo : lo + step], val[lo : lo + step])
            out[lo : lo + step] = 1 / (1 + np.exp(-z))
        return np.clip(out, EPS, 1 - EPS)


class _Adam:
    def __init__(self, shapes: list[tuple[int, ...]]) -> None:
        self.m = [np.zeros(s) for s in shapes]
        self.s = [np.zeros(s) for s in shapes]
        self.t = 0

    def step(self, params: list[np.ndarray], grads: list[np.ndarray]) -> None:
        self.t += 1
        for p, g, m, s in zip(params, grads, self.m, self.s, strict=True):
            m *= 0.9
            m += 0.1 * g
            s *= 0.999
            s += 0.001 * g * g
            p -= LR * (m / (1 - 0.9**self.t)) / (np.sqrt(s / (1 - 0.999**self.t)) + 1e-8)


def _gradients(
    fm: FM,
    idx: np.ndarray,
    val: np.ndarray,
    y: np.ndarray,
    offset: np.ndarray,
    w: np.ndarray,
    l2: float,
) -> tuple[float, np.ndarray, np.ndarray]:
    vx = fm.v[idx] * val[..., None]
    s = vx.sum(axis=1)
    pair = 0.5 * (s**2 - (vx**2).sum(axis=1)).sum(axis=1)
    p = 1 / (1 + np.exp(-(offset + fm.w0 + (fm.w[idx] * val).sum(axis=1) + pair)))
    g = w * (p - y) / w.sum()
    flat = idx.ravel()
    gw = np.bincount(flat, weights=(g[:, None] * val).ravel(), minlength=len(fm.w)) + l2 * fm.w
    gv_rows = g[:, None, None] * (val[..., None] * s[:, None, :] - vx * val[..., None])
    gv = (
        np.stack(
            [
                np.bincount(flat, weights=gv_rows[..., f].ravel(), minlength=len(fm.w))
                for f in range(fm.v.shape[1])
            ],
            axis=1,
        )
        + l2 * fm.v
    )
    return float(g.sum()), gw, gv


def _loss(fm: FM, idx: np.ndarray, val: np.ndarray, y: np.ndarray, offset: np.ndarray) -> float:
    p = fm.predict(idx, val, offset)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def game_weights(game_ids: np.ndarray) -> np.ndarray:
    """1 / frames per game, so every game carries the same total weight."""
    _, inverse, counts = np.unique(game_ids, return_inverse=True, return_counts=True)
    return 1.0 / counts[inverse]


def fit_fm(
    idx: np.ndarray,
    val: np.ndarray,
    y: np.ndarray,
    offset: np.ndarray,
    size: int,
    groups: np.ndarray,
    weights: np.ndarray,
    valid_share: float = 0.2,
) -> tuple[FM, IsotonicRegression, dict[str, Any]]:
    """Fit one FM per L2 value with early stopping on a grouped validation split; keep the best
    by validation log loss and calibrate it on that split."""
    rng = np.random.default_rng(SEED)
    uniq = np.unique(groups)
    valid_groups = set(rng.choice(uniq, size=int(len(uniq) * valid_share), replace=False))
    is_valid = np.array([g in valid_groups for g in groups])
    tr, va = np.where(~is_valid)[0], np.where(is_valid)[0]
    runs = [_fit_one(idx, val, y, offset, size, weights, tr, va, l2) for l2 in L2_GRID]
    fm, info = min(runs, key=lambda r: r[1]["best"])
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(fm.predict(idx[va], val[va], offset[va]), y[va])
    info["grid"] = [{"l2": r[1]["l2"], "best": r[1]["best"]} for r in runs]
    return fm, calibrator, info


def _fit_one(
    idx: np.ndarray,
    val: np.ndarray,
    y: np.ndarray,
    offset: np.ndarray,
    size: int,
    weights: np.ndarray,
    tr: np.ndarray,
    va: np.ndarray,
    l2: float,
) -> tuple[FM, dict[str, Any]]:
    rng = np.random.default_rng(SEED)
    fm = FM(0.0, np.zeros(size), rng.normal(0, 0.01, (size, K)))
    opt = _Adam([(1,), fm.w.shape, fm.v.shape])
    best, best_state, history, stale = np.inf, None, [], 0
    for _ in range(MAX_EPOCHS):
        order = rng.permutation(tr)
        for lo in range(0, len(order), BATCH):
            b = order[lo : lo + BATCH]
            g0, gw, gv = _gradients(fm, idx[b], val[b], y[b], offset[b], weights[b], l2)
            w0 = np.array([fm.w0])
            opt.step([w0, fm.w, fm.v], [np.array([g0]), gw, gv])
            fm.w0 = float(w0[0])
        loss = _loss(fm, idx[va], val[va], y[va], offset[va])
        history.append(round(loss, 5))
        if loss < best - 1e-5:
            best, best_state, stale = loss, (fm.w0, fm.w.copy(), fm.v.copy()), 0
        else:
            stale += 1
            if stale >= PATIENCE:
                break
    assert best_state is not None
    info = {"l2": l2, "epochs": len(history), "valid_log_loss": history, "best": round(best, 5)}
    return FM(*best_state), info


def duo_synergy(fm: FM, enc: Encoder, pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Pairwise ally term <v_a, v_b> for (champion|role, champion|role) pairs, in logit units."""
    out = []
    for a, b in pairs:
        ia, ib = enc.vocab.get(a), enc.vocab.get(b)
        if ia is None or ib is None:
            continue
        ra, rb = enc.dense + ia, enc.dense + ib
        out.append({"a": a, "b": b, "synergy_logit": float(fm.v[ra] @ fm.v[rb])})
    return out


def save_fm(path: Path, fm: FM, enc: Encoder) -> None:
    """Write parameters and the encoder to one `.npz` (var/models only)."""
    keys = np.array(sorted(enc.vocab, key=enc.vocab.get))
    np.savez_compressed(
        path, w0=fm.w0, w=fm.w, v=fm.v, mean=enc.dense_mean, std=enc.dense_std, vocab=keys
    )
