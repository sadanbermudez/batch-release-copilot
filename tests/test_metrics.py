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
