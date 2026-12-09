"""Prediction metrics used in chemometrics reports."""

from __future__ import annotations

import numpy as np


def bias(y_true, y_pred) -> float:
    return float(np.mean(np.asarray(y_pred) - np.asarray(y_true)))


def rmsep(y_true, y_pred) -> float:
    d = np.asarray(y_pred) - np.asarray(y_true)
    return float(np.sqrt(np.mean(d**2)))


def sep(y_true, y_pred) -> float:
    """Standard error of prediction: SD of residuals, bias removed."""
    d = np.asarray(y_pred) - np.asarray(y_true)
    return float(np.std(d, ddof=1))


def r2(y_true, y_pred) -> float:
    y_true = np.asarray(y_true)
    ss_res = np.sum((y_true - np.asarray(y_pred)) ** 2)
    ss_tot = np.sum((y_true - y_true.mean()) ** 2)
    return float(1 - ss_res / ss_tot)


def report(y_true, y_pred) -> dict[str, float]:
    return {
        "rmsep": rmsep(y_true, y_pred),
        "r2": r2(y_true, y_pred),
        "bias": bias(y_true, y_pred),
        "sep": sep(y_true, y_pred),
    }


def bootstrap_ci(y_true, y_pred, n_boot: int = 2000, seed: int = 0, level: float = 0.95) -> dict[str, list[float]]:
    """Percentile bootstrap CI for RMSEP and R2, resampling tablets with replacement.

    Resampling tablets treats them as independent, which holds for this data (one tablet, one row).
    """
    y_true, y_pred = np.asarray(y_true, dtype=float), np.asarray(y_pred, dtype=float)
    rng = np.random.default_rng(seed)
    n = len(y_true)
    r, q = np.empty(n_boot), np.empty(n_boot)
    for b in range(n_boot):
        i = rng.integers(0, n, n)
        r[b], q[b] = rmsep(y_true[i], y_pred[i]), r2(y_true[i], y_pred[i])
    lo, hi = 100 * (1 - level) / 2, 100 * (1 + level) / 2
    return {"rmsep": [float(np.percentile(r, lo)), float(np.percentile(r, hi))],
            "r2": [float(np.percentile(q, lo)), float(np.percentile(q, hi))]}


def paired_rmsep_diff_ci(y_true, pred_a, pred_b, n_boot: int = 2000, seed: int = 0,
                         level: float = 0.95) -> list[float]:
    """CI of RMSEP(a) - RMSEP(b) on the same tablets (paired bootstrap)."""
    y_true, a, b = (np.asarray(v, dtype=float) for v in (y_true, pred_a, pred_b))
    rng = np.random.default_rng(seed)
    n = len(y_true)
    d = np.empty(n_boot)
    for k in range(n_boot):
        i = rng.integers(0, n, n)
        d[k] = rmsep(y_true[i], a[i]) - rmsep(y_true[i], b[i])
    return [float(np.percentile(d, 100 * (1 - level) / 2)), float(np.percentile(d, 100 * (1 + level) / 2))]


def wilson_ci(k: int, n: int, z: float = 1.96) -> list[float]:
    """Wilson score interval for a proportion k/n."""
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [float(c - h), float(c + h)]
