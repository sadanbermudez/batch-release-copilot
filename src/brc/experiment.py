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
    for hw in (3, 5, 8):
        for nc in (2, 3, 5):
            pds = PDS(hw, nc).fit(xc1[idx], xc2[idx])
            r = metrics.rmsep(yv2[target], predict(model, pds.transform(xv2)))
            if best is None or r < best[0]:
                best = (r, hw, nc)
    if best is None:
        raise RuntimeError("PDS grid search found no setting")
    pds = PDS(best[1], best[2]).fit(xc1[idx], xc2[idx])
    xt2_pds = pds.transform(xt2)
    m["test_2_pds"] = metrics.report(yt2[target], predict(model, xt2_pds))
    m["pds_params"] = {"half_window": best[1], "n_components": best[2], "n_transfer": n_transfer}
    drift["test_2_pds"] = monitor.flag_rates(xt2_pds)

    # slope/bias on predictions, fitted on the same transfer tablets with reference values
    sb = SlopeBias().fit(predict(model, xc2[idx]), yc1[target].to_numpy()[idx])
    m["test_2_slope_bias"] = metrics.report(yt2[target], sb.transform(predict(model, xt2)))
    drift["test_2_slope_bias"] = drift["test_2_raw"]  # spectra unchanged, flags unchanged

    return Result(
        target, model, monitor, pds, sb,
        {k: (int(v) if isinstance(v, np.integer) else v) for k, v in gs.best_params_.items()},
        float(-gs.best_score_), m, drift, idx,
    )
