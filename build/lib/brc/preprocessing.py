"""Spectral preprocessing as sklearn transformers (stateless, row-wise)."""

from __future__ import annotations

import numpy as np
from scipy.signal import savgol_filter
from sklearn.base import BaseEstimator, TransformerMixin


class SNV(BaseEstimator, TransformerMixin):
    """Standard normal variate: centre and scale each spectrum by its own mean and SD."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        X = np.asarray(X, dtype=float)
        mu = X.mean(axis=1, keepdims=True)
        sd = X.std(axis=1, ddof=1, keepdims=True)
        return (X - mu) / sd


class SavGolDerivative(BaseEstimator, TransformerMixin):
    """Savitzky-Golay smoothing derivative along the wavelength axis."""

    def __init__(self, window=15, polyorder=2, deriv=1):
        self.window = window
        self.polyorder = polyorder
        self.deriv = deriv

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return savgol_filter(
            np.asarray(X, dtype=float),
            self.window,
            self.polyorder,
            deriv=self.deriv,
            axis=1,
        )
