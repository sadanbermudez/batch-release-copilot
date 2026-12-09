import statistics

import pytest

from brc_lab.sim.physics import (
    EPS_BCA,
    WELL_AREA_CM2,
    InstrumentError,
    LiquidHandlerSim,
    PlateReaderSim,
    WellContent,
    beer_lambert,
    true_absorbance,
)


def well(vol=225.0, protein_ug_ml=0.0, wr=200.0):
    return WellContent(volume_ul=vol, protein_ug=protein_ug_ml * vol / 1000, reagent_ul=wr)


def test_beer_lambert_linear_in_concentration_and_path():
    assert beer_lambert(EPS_BCA, 100, 0.5) == pytest.approx(2 * beer_lambert(EPS_BCA, 50, 0.5))
    assert beer_lambert(EPS_BCA, 100, 1.0) == pytest.approx(2 * beer_lambert(EPS_BCA, 100, 0.5))


def test_absorbance_monotonic_and_blank_small():
    a = [true_absorbance(well(protein_ug_ml=c)) for c in (0, 25, 50, 100, 200)]
    assert a == sorted(a)
    assert 0.03 < a[0] < 0.08          # reagent background only
    # near-linear at low A: doubling signal part doubles (within stray-light error)
    s1, s2 = a[1] - a[0], a[2] - a[0]
    assert s2 / s1 == pytest.approx(2.0, rel=0.02)


def test_stray_light_rolls_off_at_high_absorbance():
    lo = true_absorbance(well(protein_ug_ml=50)) - true_absorbance(well(protein_ug_ml=0))
    hi_a = true_absorbance(well(protein_ug_ml=400))
    ideal = beer_lambert(EPS_BCA, 400, 225 / 1000 / WELL_AREA_CM2) * (200 / 225)
    assert hi_a < ideal and lo > 0


def test_noise_is_zero_mean_with_expected_scale():
    r = PlateReaderSim(seed=3)
    r.load_plate({f"A{i}" if i < 13 else "B1": well(protein_ug_ml=100) for i in range(1, 13)})
    vals = []
    for _ in range(200):
        vals.append(r.read_absorbance(562, ["A1"])["A1"])
    true = true_absorbance(well(protein_ug_ml=100))
    assert statistics.fmean(vals) == pytest.approx(true, rel=0.01)
    sd = statistics.stdev(vals)
    assert 0.003 < sd < 0.02


def test_lid_open_fault_sets_error_state_and_recovers():
    r = PlateReaderSim(seed=0)
    r.load_plate({"A1": well()})
    r.lid_open = True
    with pytest.raises(InstrumentError) as e:
        r.read_absorbance(562)
    assert e.value.code == "LidOpen" and r.state == "error"
    r.recover()
    assert r.state == "idle" and r.read_absorbance(562)


def test_temperature_ramp_and_not_reached_fault():
    t = [0.0]
    r = PlateReaderSim(seed=0, ramp_c_per_s=0.5, clock=lambda: t[0])
    r.load_plate({"A1": well()})
    r.set_temperature(37.0)
    with pytest.raises(InstrumentError) as e:
        r.read_absorbance(562)
    assert e.value.code == "TemperatureNotReached"
    r.recover()
    t[0] = 20.0                                   # 22 + 0.5*20 = 32 C: still short
    assert r.current_temperature() == pytest.approx(32.0)
    assert not r.temperature_reached()
    t[0] = 40.0
    assert r.temperature_reached()
    assert r.read_absorbance(562)


def test_one_shot_injected_faults():
    r = PlateReaderSim()
    r.load_plate({"A1": well()})
    r.fault_next = "temperature"
    with pytest.raises(InstrumentError):
        r.read_absorbance(562)
    r.recover()
    assert r.read_absorbance(562)                 # one-shot: next read fine


def test_setpoint_range_and_wavelength_range():
    r = PlateReaderSim()
    with pytest.raises(InstrumentError):
        r.set_temperature(60)
    r.load_plate({"A1": well()})
    with pytest.raises(InstrumentError):
        r.read_absorbance(900)


def test_liquid_handler_volumes_and_overflow():
    h = LiquidHandlerSim()
    h.transfer("WR", "A1", 200)
    h.transfer("DILUENT", "A1", 100)
    with pytest.raises(InstrumentError) as e:
        h.transfer("DILUENT", "A1", 100)
    assert e.value.code == "WellOverflow"
    with pytest.raises(InstrumentError) as e:
        h.transfer("WR", "A2", 0.5)
    assert e.value.code == "VolumeOutOfRange"
    with pytest.raises(InstrumentError) as e:
        h.transfer("NOPE", "A2", 10)
    assert e.value.code == "UnknownSource"
    assert h.sources["WR"]["volume_ul"] == 30000 - 200


def test_liquid_handler_mixing_gives_expected_concentration():
    h = LiquidHandlerSim()
    h.transfer("BSA_STD", "A1", 12.5)
    h.transfer("DILUENT", "A1", 12.5)
    assert h.plate["A1"].protein_ug_ml == pytest.approx(1000.0)


def test_tip_missing_fault_blocks_until_recovered():
    h = LiquidHandlerSim()
    h.fault_next = "tip_missing"
    with pytest.raises(InstrumentError):
        h.transfer("WR", "A1", 10)
    with pytest.raises(InstrumentError) as e:
        h.transfer("WR", "A1", 10)
    assert e.value.code == "DeviceInError"
    h.recover()
    h.transfer("WR", "A1", 10)
