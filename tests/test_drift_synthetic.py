"""Drift monitor on synthetic spectra: runs offline, no dataset needed."""
import numpy as np
import pytest

from brc.drift import DriftMonitor

WAVES = np.arange(600, 1900, 2.0)


def _spectra(n, seed, shift_nm=0.0):
    """Smooth NIR-like spectra: a few Gaussian bands whose heights vary per sample, plus small noise."""
    rng = np.random.default_rng(seed)
    centres = np.array([980.0, 1210.0, 1450.0, 1700.0])
    heights = rng.normal(1.0, 0.15, (n, centres.size))
    axis = WAVES - shift_nm
    bands = np.exp(-((axis[None, :] - centres[:, None]) ** 2) / (2 * 40.0**2))
    # small smooth baseline variation gives the residual space a decaying spectrum, as real NIR data has
    k = np.arange(1, 41)
    baseline = rng.normal(0, 0.004, (n, k.size)) @ np.cos(np.pi * k[:, None] * (WAVES[None, :] - WAVES[0]) / np.ptp(WAVES))
    return heights @ bands + 0.4 + baseline + rng.normal(0, 0.0005, (n, WAVES.size))


@pytest.fixture(scope="module")
def monitor():
    return DriftMonitor(n_components=5).fit(_spectra(300, 0))


def test_in_control_data_has_low_false_alarm_rate(monitor):
    assert monitor.flag_rates(_spectra(200, 1))["any_99"] < 0.10


def test_wavelength_shift_is_flagged(monitor):
    rates = monitor.flag_rates(_spectra(200, 2, shift_nm=4.0))
    assert rates["any_99"] > 0.85


def test_larger_shift_gives_larger_statistics(monitor):
    t2a, qa = monitor.statistics(_spectra(50, 3, shift_nm=1.0))
    t2b, qb = monitor.statistics(_spectra(50, 3, shift_nm=4.0))
    assert qb.mean() > qa.mean()


def test_limits_are_ordered_and_positive(monitor):
    lim = monitor.limits_
    assert 0 < lim["t2_95"] < lim["t2_99"] and 0 < lim["q_95"] < lim["q_99"]


def test_unfitted_monitor_cannot_be_serialised():
    with pytest.raises(RuntimeError):
        DriftMonitor().to_json()
