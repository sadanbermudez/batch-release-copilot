import numpy as np
import pytest

from brc import metrics


def test_known_values():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    p = y + 1.0
    assert metrics.rmsep(y, p) == pytest.approx(1.0)
    assert metrics.bias(y, p) == pytest.approx(1.0)
    assert metrics.sep(y, p) == pytest.approx(0.0)
    assert metrics.r2(y, y) == pytest.approx(1.0)


def test_bootstrap_ci_brackets_point_estimate():
    rng = np.random.default_rng(1)
    y = rng.normal(200, 15, 300)
    p = y + rng.normal(0, 4, 300)
    ci = metrics.bootstrap_ci(y, p, n_boot=300, seed=2)
    assert ci["rmsep"][0] < metrics.rmsep(y, p) < ci["rmsep"][1]
    assert ci["r2"][0] < metrics.r2(y, p) < ci["r2"][1]


def test_paired_diff_ci_sign():
    rng = np.random.default_rng(3)
    y = rng.normal(0, 10, 400)
    good, bad = y + rng.normal(0, 2, 400), y + rng.normal(0, 6, 400)
    lo, hi = metrics.paired_rmsep_diff_ci(y, bad, good, n_boot=300)
    assert lo > 0 and hi > lo


def test_wilson_ci():
    lo, hi = metrics.wilson_ci(26, 500)
    assert lo < 0.052 < hi
    assert metrics.wilson_ci(0, 0) == [0.0, 1.0]
