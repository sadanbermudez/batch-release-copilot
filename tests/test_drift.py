from brc.data import select
from brc.drift import DriftMonitor


def test_drift_flags_instrument_2_not_instrument_1(tidy, assay_result):
    mon = assay_result.monitor
    r1 = mon.flag_rates(select(tidy, "test", 1)[0])
    r2 = mon.flag_rates(select(tidy, "test", 2)[0])
    assert r1["any_99"] < 0.15
    assert r2["any_99"] > 0.95


def test_json_roundtrip_gives_same_statistics(tidy, assay_result):
    x = select(tidy, "test", 2)[0][:20]
    mon2 = DriftMonitor.from_json(assay_result.monitor.to_json())
    t2a, qa = assay_result.monitor.statistics(x)
    t2b, qb = mon2.statistics(x)
    assert abs(t2a - t2b).max() < 1e-8 and abs(qa - qb).max() < 1e-8
