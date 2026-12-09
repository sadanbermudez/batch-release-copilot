import numpy as np

from brc.data import select


def test_row_counts_and_columns(tidy):
    assert len(tidy) == 2 * (155 + 40 + 460)
    for col in ("tablet_id", "instrument", "split", "wavelengths", "spectrum", "assay"):
        assert col in tidy.columns


def test_shapes_and_wavelengths(tidy):
    x, y, ids = select(tidy, "test", 1)
    assert x.shape == (460, 650)
    assert y.shape == (460, 3)
    wl = tidy.iloc[0]["wavelengths"]
    assert wl[0] == 600 and wl[-1] == 1898 and np.all(np.diff(wl) == 2)


def test_same_tablets_on_both_instruments(tidy):
    _, _, ids1 = select(tidy, "calibrate", 1)
    _, _, ids2 = select(tidy, "calibrate", 2)
    assert (ids1 == ids2).all()
    assert np.isfinite(select(tidy, "calibrate", 1)[0]).all()
