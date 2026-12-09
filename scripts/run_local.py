"""Run the B1 experiment locally with MLflow (SQLite store in mlruns/) and write results JSON."""

import json
import sys
import tempfile
from pathlib import Path

import mlflow
import mlflow.sklearn

from brc.data import DEFAULT_PATH, load_tidy, to_parquet
from brc.experiment import run_target

TRUSTED = ["brc.preprocessing.SNV", "brc.preprocessing.SavGolDerivative"]
ROOT = Path(__file__).resolve().parents[1]
mlflow.set_tracking_uri(f"sqlite:///{(ROOT / 'mlruns' / 'mlflow.db').as_posix()}")
(ROOT / "mlruns").mkdir(exist_ok=True)
mlflow.set_experiment("b1-tablet-soft-sensor")

df = load_tidy(ROOT / DEFAULT_PATH)
to_parquet(df, ROOT / "data/interim/tablets_tidy.parquet")
results = {}
for target in sys.argv[1:] or ["assay", "hardness"]:
    with mlflow.start_run(run_name=f"pls-{target}"):
        r = run_target(df, target)
        mlflow.log_params({"target": target, **r.best_params, "n_transfer": len(r.transfer_idx),
                           **{f"pds_{k}": v for k, v in r.metrics["pds_params"].items()}})
        mlflow.log_metric("cv_rmse", r.cv_rmse)
        for name, mm in r.metrics.items():
            if name == "pds_params":
                continue
            for k, v in mm.items():
                mlflow.log_metric(f"{name}_{k}", v)
        for name, rates in r.drift.items():
            for k, v in rates.items():
                mlflow.log_metric(f"drift_{name}_{k}", v)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "drift_monitor.json"
            p.write_text(r.monitor.to_json())
            mlflow.log_artifact(str(p))
        mlflow.sklearn.log_model(r.model, name="model", code_paths=[str(ROOT / "src/brc")],
                                 skops_trusted_types=TRUSTED)
        results[target] = {"best_params": r.best_params, "cv_rmse": r.cv_rmse,
                           "limits": r.monitor.limits_, "metrics": r.metrics, "drift": r.drift,
                           **(r.extra or {})}
out = ROOT / "docs/results/b1_local_results.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
