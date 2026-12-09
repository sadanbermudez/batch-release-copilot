"""The B1 experiment: train on instrument 1, test on 1, degrade on 2, transfer, recover."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import metrics
from .data import select
from .drift import DriftMonitor
from .model import fit_cv, predict
from .transfer import PDS, SlopeBias, kennard_stone

N_TRANSFER = 20
# Widened after the first grid put the best window (8) at its edge. Tuned on validate_2 only.
PDS_HALF_WINDOWS = (3, 5, 8, 12, 16, 24)
PDS_COMPONENTS = (1, 2, 3, 5, 8)
N_BOOT = 2000


@dataclass
class Result:
    target: str
    model: object
    monitor: DriftMonitor
    pds: PDS
    slope_bias: SlopeBias
    best_params: dict
    cv_rmse: float
    metrics: dict
    drift: dict
    transfer_idx: np.ndarray
    extra: dict | None = None  # bootstrap CIs, PDS grid, in-control false-alarm rate


def run_target(df, target: str = "assay", n_transfer: int = N_TRANSFER) -> Result:
    xc1, yc1, _ = select(df, "calibrate", 1)
    xv1, yv1, _ = select(df, "validate", 1)
    xt1, yt1, _ = select(df, "test", 1)
    xc2, _, _ = select(df, "calibrate", 2)
    xv2, yv2, _ = select(df, "validate", 2)
    xt2, yt2, _ = select(df, "test", 2)

    # 1. instrument-1 model, tuned by CV on calibrate_1 only
    gs = fit_cv(xc1, yc1[target])
    model = gs.best_estimator_
    m = {
        "validate_1": metrics.report(yv1[target], predict(model, xv1)),
        "test_1": metrics.report(yt1[target], predict(model, xt1)),
        "test_2_raw": metrics.report(yt2[target], predict(model, xt2)),
    }

    # 2. drift monitor from calibrate_1 spectra, same preprocessing as the model
    sg = model.named_steps["sg"]
    monitor = DriftMonitor(n_components=5, window=sg.window, deriv=sg.deriv).fit(xc1)
    drift = {
        "calibrate_1": monitor.flag_rates(xc1),
        "validate_1": monitor.flag_rates(xv1),
        "test_1": monitor.flag_rates(xt1),
        "test_2_raw": monitor.flag_rates(xt2),
    }

    # 3. transfer set: tablets from calibrate_2 chosen by Kennard-Stone (paired rows in calibrate_1)
    idx = kennard_stone(xc2, n_transfer)
    # PDS settings picked on validate_2 (never on test_2)
    best: tuple[float, int, int] | None = None
    grid = []
    for hw in PDS_HALF_WINDOWS:
        for nc in PDS_COMPONENTS:
            pds = PDS(hw, nc).fit(xc1[idx], xc2[idx])
            r = metrics.rmsep(yv2[target], predict(model, pds.transform(xv2)))
            grid.append({"half_window": hw, "n_components": nc, "rmsep_validate_2": r})
            if best is None or r < best[0]:
                best = (r, hw, nc)
    if best is None:
        raise RuntimeError("PDS grid search found no setting")
    pds = PDS(best[1], best[2]).fit(xc1[idx], xc2[idx])
    xt2_pds = pds.transform(xt2)
    p_t2_pds = predict(model, xt2_pds)
    m["test_2_pds"] = metrics.report(yt2[target], p_t2_pds)
    m["pds_params"] = {"half_window": best[1], "n_components": best[2], "n_transfer": n_transfer}
    drift["test_2_pds"] = monitor.flag_rates(xt2_pds)

    # slope/bias on predictions, fitted on the same transfer tablets with reference values
    sb = SlopeBias().fit(predict(model, xc2[idx]), yc1[target].to_numpy()[idx])
    m["test_2_slope_bias"] = metrics.report(yt2[target], sb.transform(predict(model, xt2)))
    drift["test_2_slope_bias"] = drift["test_2_raw"]  # spectra unchanged, flags unchanged

    # uncertainty: bootstrap over tablets; false alarms on in-control data (instrument 1, validate + test)
    p_t1, p_t2 = predict(model, xt1), predict(model, xt2)
    p_sb = sb.transform(p_t2)
    ci = {
        "test_1": metrics.bootstrap_ci(yt1[target], p_t1, N_BOOT),
        "test_2_raw": metrics.bootstrap_ci(yt2[target], p_t2, N_BOOT),
        "test_2_pds": metrics.bootstrap_ci(yt2[target], p_t2_pds, N_BOOT),
        "test_2_slope_bias": metrics.bootstrap_ci(yt2[target], p_sb, N_BOOT),
        "validate_1": metrics.bootstrap_ci(yv1[target], predict(model, xv1), N_BOOT),
        "paired_diff_rmsep_raw_minus_pds_test_2": metrics.paired_rmsep_diff_ci(yt2[target], p_t2, p_t2_pds, N_BOOT),
        "paired_diff_rmsep_pds_minus_test_1": metrics.paired_rmsep_diff_ci(
            yt2[target], p_t2_pds, p_t1, N_BOOT),  # same tablets measured on both instruments
    }
    n_ic = len(xv1) + len(xt1)
    k_ic = int(round(drift["validate_1"]["any_99"] * len(xv1) + drift["test_1"]["any_99"] * len(xt1)))
    p_ic = k_ic / n_ic
    false_alarm = {
        "level": 99, "n_spectra": n_ic, "n_flagged": k_ic, "rate": p_ic,
        "wilson_95": metrics.wilson_ci(k_ic, n_ic),
        "nominal": 0.01,
        "p_any_flag_in_5_spectra": 1 - (1 - p_ic) ** 5,
        "calibrate_1_in_sample_rate": drift["calibrate_1"]["any_99"],
    }
    extra = {"bootstrap_95": ci, "pds_grid": grid, "pds_grid_best_on_edge": {
                 "half_window": best[1] in (PDS_HALF_WINDOWS[0], PDS_HALF_WINDOWS[-1]),
                 "n_components": best[2] == PDS_COMPONENTS[-1],  # 1 component is the smallest possible, so not an open edge
                 "n_components_is_minimum": best[2] == PDS_COMPONENTS[0]},
             "false_alarm_in_control": false_alarm,
             "validate_1_sd": float(np.std(yv1[target], ddof=1)), "test_1_sd": float(np.std(yt1[target], ddof=1))}

    return Result(
        target, model, monitor, pds, sb,
        {k: (int(v) if isinstance(v, np.integer) else v) for k, v in gs.best_params_.items()},
        float(-gs.best_score_), m, drift, idx, extra,
    )
