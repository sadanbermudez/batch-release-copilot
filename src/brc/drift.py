"""Drift detection with PCA: Hotelling T2 and Q-residual (SPE) against calibration limits.

This is the usual PAT / chemometrics monitor. Limits come from calibration spectra only.
T2 limit: F distribution. Q limit: Jackson-Mudholkar approximation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
from scipy import stats
from sklearn.decomposition import PCA

from .preprocessing import SNV, SavGolDerivative


@dataclass
class DriftMonitor:
    n_components: int = 5
    window: int = 15
    deriv: int = 1
    levels: tuple = (0.95, 0.99)
    _pre: tuple | None = field(default=None, init=False, repr=False)
    pca_: PCA | None = field(default=None, init=False, repr=False)
    limits_: dict = field(default_factory=dict, init=False)

    def _prep(self, X):
        X = SNV().transform(X)
        return SavGolDerivative(self.window, 2, self.deriv).transform(X)

    def fit(self, X_cal):
        Z = self._prep(X_cal)
        self.pca_ = PCA(n_components=self.n_components).fit(Z)
        n = Z.shape[0]
        a = self.n_components
        for lvl in self.levels:
            t2 = a * (n * n - 1) / (n * (n - a)) * stats.f.ppf(lvl, a, n - a)
            self.limits_[f"t2_{int(lvl * 100)}"] = float(t2)
            self.limits_[f"q_{int(lvl * 100)}"] = float(self._q_limit(Z, lvl))
        return self

    def _q_limit(self, Z, lvl):
        """Jackson-Mudholkar limit from residual eigenvalues (not retained by the PCA)."""
        Zc = Z - self.pca_.mean_
        full = np.linalg.svd(Zc, compute_uv=False) ** 2 / (Z.shape[0] - 1)
        theta = [np.sum(full[self.n_components :] ** k) for k in (1, 2, 3)]
        h0 = 1 - 2 * theta[0] * theta[2] / (3 * theta[1] ** 2)
        c = stats.norm.ppf(lvl)
        inner = (
            c * np.sqrt(2 * theta[1] * h0**2) / theta[0]
            + 1
            + theta[1] * h0 * (h0 - 1) / theta[0] ** 2
        )
        return theta[0] * inner ** (1 / h0)

    def statistics(self, X):
        Z = self._prep(X)
        scores = self.pca_.transform(Z)
        t2 = np.sum(scores**2 / self.pca_.explained_variance_, axis=1)
        resid = (Z - self.pca_.mean_) - scores @ self.pca_.components_
        q = np.sum(resid**2, axis=1)
        return t2, q

    def flags(self, X, level: int = 99):
        t2, q = self.statistics(X)
        f_t2 = t2 > self.limits_[f"t2_{level}"]
        f_q = q > self.limits_[f"q_{level}"]
        return t2, q, f_t2, f_q

    def flag_rates(self, X) -> dict[str, float]:
        out = {}
        for level in (95, 99):
            _, _, f_t2, f_q = self.flags(X, level)
            out[f"t2_{level}"] = float(f_t2.mean())
            out[f"q_{level}"] = float(f_q.mean())
            out[f"any_{level}"] = float((f_t2 | f_q).mean())
        return out

    def to_json(self) -> str:
        if self.pca_ is None:
            raise RuntimeError("DriftMonitor is not fitted")
        return json.dumps(
            {
                "n_components": self.n_components,
                "window": self.window,
                "deriv": self.deriv,
                "limits": self.limits_,
                "mean": self.pca_.mean_.tolist(),
                "components": self.pca_.components_.tolist(),
                "explained_variance": self.pca_.explained_variance_.tolist(),
            }
        )

    @classmethod
    def from_json(cls, text: str) -> DriftMonitor:
        d = json.loads(text)
        m = cls(d["n_components"], d["window"], d["deriv"])
        pca = PCA(n_components=d["n_components"])
        pca.mean_ = np.array(d["mean"])
        pca.components_ = np.array(d["components"])
        pca.explained_variance_ = np.array(d["explained_variance"])
        m.pca_ = pca
        m.limits_ = d["limits"]
        return m
