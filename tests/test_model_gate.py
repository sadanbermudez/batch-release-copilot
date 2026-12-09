"""Quality gate. Baseline measured 2026-12-09: assay RMSEP on test_1 = 4.29 (mg/tablet).

The gate fails if it exceeds the baseline plus a margin of about 15%.
"""

ASSAY_RMSEP_TEST1_MAX = 5.0
ASSAY_R2_TEST1_MIN = 0.90
PDS_RMSEP_TEST2_MAX = 5.5  # raw instrument 2 gives 5.92; transfer must beat it clearly


def test_assay_rmsep_gate(assay_result):
    m = assay_result.metrics["test_1"]
    assert m["rmsep"] <= ASSAY_RMSEP_TEST1_MAX, m
    assert m["r2"] >= ASSAY_R2_TEST1_MIN, m


def test_transfer_recovers_instrument_2(assay_result):
    raw = assay_result.metrics["test_2_raw"]["rmsep"]
    pds = assay_result.metrics["test_2_pds"]["rmsep"]
    assert pds < raw
    assert pds <= PDS_RMSEP_TEST2_MAX
