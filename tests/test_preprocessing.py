import numpy as np

from brc.preprocessing import SNV, SavGolDerivative

rng = np.random.default_rng(0)
X = rng.normal(size=(8, 60)).cumsum(axis=1) + 5


def test_snv_rows_zero_mean_unit_sd():
    Z = SNV().transform(X)
    assert np.allclose(Z.mean(axis=1), 0, atol=1e-12)
    assert np.allclose(Z.std(axis=1, ddof=1), 1)


def test_snv_invariant_to_offset_and_scale():
    assert np.allclose(SNV().transform(X), SNV().transform(3 * X + 7))


def test_savgol_first_derivative_of_line_is_constant():
    line = np.tile(np.arange(60, dtype=float) * 2.0, (3, 1))
    d = SavGolDerivative(window=11, polyorder=2, deriv=1).transform(line)
    assert np.allclose(d, 2.0)


def test_shape_preserved():
    assert SavGolDerivative().transform(X).shape == X.shape
