"""Cross-validated evaluation with bootstrap CIs."""
from __future__ import annotations

import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegressionCV, RidgeCV
from sklearn.metrics import roc_auc_score
from sklearn.decomposition import PCA
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def make_model(kind: str, task: str, seed: int = 0, wide: bool = False):
    if kind == "ridge":
        if task == "reg":
            return make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-1, 4, 12)))
        return make_pipeline(StandardScaler(), LogisticRegressionCV(
            Cs=np.logspace(-4, 1, 6), cv=3, max_iter=2000, scoring="roc_auc"))
    cls = HistGradientBoostingRegressor if task == "reg" else HistGradientBoostingClassifier
    gb = cls(max_iter=150, learning_rate=0.05, max_depth=3, random_state=seed)
    if wide:  # PCA inside the fold (fit on train only) keeps boosting tractable on 500-2500 dims
        return make_pipeline(StandardScaler(), PCA(32, random_state=seed), gb)
    return gb


def oof_predict(x: np.ndarray, y: np.ndarray, folds: np.ndarray, kind: str, task: str) -> np.ndarray:
    pred = np.zeros(len(y))
    for f in np.unique(folds):
        te = folds == f
        m = make_model(kind, task, wide=x.shape[1] > 64).fit(x[~te], y[~te])
        pred[te] = m.predict_proba(x[te])[:, 1] if task == "clf" else m.predict(x[te])
    return pred


def metric(y: np.ndarray, p: np.ndarray, task: str) -> float:
    if task == "clf":
        return float(roc_auc_score(y, p)) if len(np.unique(y)) > 1 else float("nan")
    r = spearmanr(y, p).statistic
    return float(0.0 if np.isnan(r) else r)


def bootstrap(y, preds: list[np.ndarray], task: str, n_boot: int = 500, seed: int = 0,
              other: list[np.ndarray] | None = None):
    """Bootstrap over samples; each replicate averages the metric over the CV repeats.

    Returns (point, lo, hi) or, with `other`, the same for the paired difference preds - other.
    """
    rng = np.random.default_rng(seed)
    n = len(y)

    def stat(idx, ps):
        return float(np.nanmean([metric(y[idx], p[idx], task) for p in ps]))

    full = np.arange(n)
    point = stat(full, preds) - (stat(full, other) if other else 0.0)
    boots = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        boots.append(stat(idx, preds) - (stat(idx, other) if other else 0.0))
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return point, float(lo), float(hi)
