#!/usr/bin/env python
"""Staged exercise (B8): a data-feed fault on the instrument-2 stream, caught by the T2/Q drift monitor.

The fault: the feed for instrument 2 arrives with its wavelength axis shifted by +4 nm (the spectra are
mapped onto the wrong channels). The monitored path is the production one: PDS calibration transfer,
then the instrument-1 PLS model and the Hotelling T2 / Q drift monitor fitted on calibrate_1.

    python scripts/staged_incident.py [--shift 4] [--out docs/results/incident_staged.json]

Needs the Shootout data (scripts/get_data.sh). Runs locally against a model trained by the same code that
the Databricks job registers (brc.experiment.run_target); it does not call the endpoint.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from brc import metrics
from brc.data import DEFAULT_PATH, load_tidy, select
from brc.experiment import run_target
from brc.model import predict

ROOT = Path(__file__).resolve().parents[1]
BATCH = 10               # tablets per scoring batch
N_BATCHES = 30
FAULT_FROM = 16          # first faulted batch (1-based)
ALERT_RATE = 0.30        # a batch alerts when >= 30 % of its tablets exceed a 99 % limit (T2 or Q)


def shift_axis(x: np.ndarray, wl: np.ndarray, nm: float) -> np.ndarray:
    """Spectra as delivered when the axis is wrong by +nm: the value measured at wl is filed under wl + nm."""
    return np.vstack([np.interp(wl, wl + nm, row) for row in x])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shift", type=float, default=4.0)
    ap.add_argument("--target", default="assay")
    ap.add_argument("--out", default=str(ROOT / "docs/results/incident_staged.json"))
    a = ap.parse_args()

    df = load_tidy(ROOT / DEFAULT_PATH)
    res = run_target(df, a.target)
    mon, model, pds = res.monitor, res.model, res.pds
    xt2, yt2, _ = select(df, "test", 2)
    wl = df[(df.instrument == 2) & (df.split == "test")].iloc[0].wavelengths
    y = yt2[a.target].to_numpy()

    def path(x):
        """Production path for instrument 2: transfer, drift statistics, prediction."""
        z = pds.transform(x)
        t2, q, f_t2, f_q = mon.flags(z, 99)
        return t2, q, f_t2 | f_q, predict(model, z)

    out: dict = {"staged_exercise": True, "target": a.target, "shift_nm": a.shift,
                 "axis_step_nm": float(np.median(np.diff(wl))), "n_test_2": int(len(y)),
                 "limits_99": {"t2": mon.limits_["t2_99"], "q": mon.limits_["q_99"]}}

    # 1. before / after on the same tablets
    t2_ok, q_ok, fl_ok, p_ok = path(xt2)
    t2_bad, q_bad, fl_bad, p_bad = path(shift_axis(xt2, wl, a.shift))
    out["clean"] = {"flag_rate_99": float(fl_ok.mean()), "median_t2": float(np.median(t2_ok)),
                    "median_q": float(np.median(q_ok)), **metrics.report(y, p_ok)}
    out["faulted"] = {"flag_rate_99": float(fl_bad.mean()), "median_t2": float(np.median(t2_bad)),
                      "median_q": float(np.median(q_bad)), **metrics.report(y, p_bad)}
    out["instrument_1_reference_flag_rate_99"] = float(mon.flag_rates(select(df, "test", 1)[0])["any_99"])

    # 2. sensitivity: how small a shift is caught
    sens = {}
    for nm in (0.5, 1, 2, 4, 8):
        _, _, f, p = path(shift_axis(xt2, wl, nm))
        sens[str(nm)] = {"flag_rate_99": float(f.mean()), "rmsep": float(metrics.rmsep(y, p))}
    out["sensitivity"] = sens

    # 3. replayed stream: batches of tablets, the feed breaks at batch FAULT_FROM
    rng = np.random.default_rng(0)
    stream = []
    first_alert = None
    for b in range(1, N_BATCHES + 1):
        idx = rng.choice(len(y), BATCH, replace=False)
        x = xt2[idx]
        if b >= FAULT_FROM:
            x = shift_axis(x, wl, a.shift)
        _, _, f, p = path(x)
        rate = float(f.mean())
        alert = rate >= ALERT_RATE
        if alert and first_alert is None:
            first_alert = b
        stream.append({"batch": b, "faulted": b >= FAULT_FROM, "flag_rate_99": rate, "alert": alert,
                       "rmsep": float(metrics.rmsep(y[idx], p))})
    out["stream"] = stream
    out["fault_from_batch"] = FAULT_FROM
    out["first_alert_batch"] = first_alert
    out["false_alerts_before_fault"] = sum(s["alert"] for s in stream if not s["faulted"])
    out["missed_after_fault"] = sum(not s["alert"] for s in stream if s["faulted"])

    Path(a.out).write_text(json.dumps(out, indent=1))
    c, f = out["clean"], out["faulted"]
    print(f"clean   : flag rate {c['flag_rate_99']:.2f}  RMSEP {c['rmsep']:.2f}  bias {c['bias']:.2f}")
    print(f"faulted : flag rate {f['flag_rate_99']:.2f}  RMSEP {f['rmsep']:.2f}  bias {f['bias']:.2f}")
    print("sensitivity (shift nm: flag rate, RMSEP):", {k: (round(v['flag_rate_99'], 2), round(v['rmsep'], 2)) for k, v in sens.items()})
    print(f"stream: fault from batch {FAULT_FROM}, first alert batch {first_alert}, "
          f"false alerts before {out['false_alerts_before_fault']}, missed after {out['missed_after_fault']}")


if __name__ == "__main__":
    main()
