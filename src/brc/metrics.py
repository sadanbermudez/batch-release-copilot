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
