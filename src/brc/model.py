"""PLS regression with preprocessing; components and filter chosen by CV on calibration data."""

from __future__ import annotations

import numpy as np
from sklearn.cross_decomposition import PLSRegression
from sklearn.model_selection import GridSearchCV, KFold
from sklearn.pipeline import Pipeline

from .preprocessing import SNV, SavGolDerivative


def make_pipeline(n_components=5, window=15, deriv=1, polyorder=2) -> Pipeline:
    return Pipeline(
        [
            ("snv", SNV()),
            ("sg", SavGolDerivative(window=window, polyorder=polyorder, deriv=deriv)),
            ("pls", PLSRegression(n_components=n_components, scale=False)),
        ]
    )


def fit_cv(
    X,
    y,
    max_components: int = 15,
    windows=(11, 21),
    derivs=(1, 2),
    n_splits: int = 5,
    seed: int = 0,
) -> GridSearchCV:
    """Grid search over components and SG settings using K-fold CV on the data passed in.

    Pass calibration data only; nothing from validate/test is touched here.
    """
    grid = {
        "pls__n_components": list(range(1, max_components + 1)),
        "sg__window": list(windows),
        "sg__deriv": list(derivs),
    }
    gs = GridSearchCV(
        make_pipeline(),
        grid,
        cv=KFold(n_splits, shuffle=True, random_state=seed),
        scoring="neg_root_mean_squared_error",
        n_jobs=1,
        refit=True,
    )
    gs.fit(np.asarray(X), np.asarray(y).ravel())
    return gs


def predict(model, X) -> np.ndarray:
    return np.asarray(model.predict(np.asarray(X))).ravel()
