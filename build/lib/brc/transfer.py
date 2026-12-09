"""Calibration transfer from a secondary instrument to the master instrument.

Two methods:
- slope/bias correction on predictions (needs reference values for transfer samples)
- piecewise direct standardisation (PDS, Wang et al. 1991) on spectra (needs the same
  tablets measured on both instruments, no reference values)
"""

from __future__ import annotations

import numpy as np
from sklearn.cross_decomposition import PLSRegression


def kennard_stone(X, k: int) -> np.ndarray:
    """Pick k representative rows (indices) by the Kennard-Stone algorithm."""
    X = np.asarray(X)
    d = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=2)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    chosen = [int(i), int(j)]
    mind = np.minimum(d[i], d[j])
    while len(chosen) < k:
        nxt = int(np.argmax(np.where(np.isin(np.arange(len(X)), chosen), -1, mind)))
        chosen.append(nxt)
        mind = np.minimum(mind, d[nxt])
    return np.array(chosen)


class PDS:
    """Map slave-instrument spectra into master-instrument space, one window at a time."""

    def __init__(self, half_window: int = 5, n_components: int = 3):
        self.half_window = half_window
        self.n_components = n_components

    def fit(self, X_master, X_slave):
        X_master, X_slave = np.asarray(X_master), np.asarray(X_slave)
        p = X_master.shape[1]
        w = self.half_window
        self.coefs_ = []
        self.windows_ = []
        self.x_mean_ = X_slave.mean(axis=0)
        self.y_mean_ = X_master.mean(axis=0)
        for j in range(p):
            lo, hi = max(0, j - w), min(p, j + w + 1)
            xs = X_slave[:, lo:hi] - self.x_mean_[lo:hi]
            ys = X_master[:, j] - self.y_mean_[j]
            nc = min(self.n_components, xs.shape[1], xs.shape[0] - 1)
            pls = PLSRegression(n_components=nc, scale=False).fit(xs, ys)
            self.coefs_.append(np.asarray(pls.coef_).ravel())
            self.windows_.append((lo, hi))
        return self

    def transform(self, X_slave):
        X_slave = np.asarray(X_slave)
        out = np.empty_like(X_slave, dtype=float)
        for j, (c, (lo, hi)) in enumerate(zip(self.coefs_, self.windows_, strict=True)):
            out[:, j] = (X_slave[:, lo:hi] - self.x_mean_[lo:hi]) @ c + self.y_mean_[j]
        return out


class SlopeBias:
    """Linear correction of slave-instrument predictions: y_ref ~ a * y_pred + b."""

    def fit(self, y_pred, y_ref):
        self.slope_, self.intercept_ = np.polyfit(np.ravel(y_pred), np.ravel(y_ref), 1)
        return self

    def transform(self, y_pred):
        return self.slope_ * np.asarray(y_pred) + self.intercept_
