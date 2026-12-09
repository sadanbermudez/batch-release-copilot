# Databricks notebook source
"""Train the instrument-1 PLS model, log to the workspace MLflow experiment, register in UC.

Registers <catalog>.<schema>.tablet_assay_pls and sets alias `challenger` (scripts/promote.py promotes it).
The drift monitor (T2/Q limits) is stored as a JSON artifact on the run and in the UC volume.
"""

import json
import os
import tempfile
from pathlib import Path

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")
dbutils.widgets.text("experiment", "")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")
    experiment = dbutils.widgets.get("experiment")


import numpy as np
import mlflow
import mlflow.sklearn
from mlflow import MlflowClient
from pyspark.sql import SparkSession

import brc
from brc.data import select
from brc.experiment import run_target

spark = SparkSession.builder.getOrCreate()
pdf = spark.table(f"{a.catalog}.{a.schema}.silver_spectra").toPandas()
pdf["spectrum"] = pdf["spectrum"].map(np.asarray)
pdf["wavelengths"] = pdf["wavelengths"].map(np.asarray)

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(a.experiment)
name = f"{a.catalog}.{a.schema}.tablet_assay_pls"
TRUSTED = ["brc.preprocessing.SNV", "brc.preprocessing.SavGolDerivative"]

with mlflow.start_run(run_name="pls-assay") as run:
    r = run_target(pdf, "assay")
    mlflow.log_params({"target": "assay", **r.best_params, "n_transfer": len(r.transfer_idx)})
    mlflow.log_metric("cv_rmse", r.cv_rmse)
    for k, mm in r.metrics.items():
        if k == "pds_params":
            continue
        for kk, v in mm.items():
            mlflow.log_metric(f"{k}_{kk}", v)
    for k, rates in r.drift.items():
        for kk, v in rates.items():
            mlflow.log_metric(f"drift_{k}_{kk}", v)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "drift_monitor.json"
        f.write_text(r.monitor.to_json())
        mlflow.log_artifact(str(f))
    xc1 = select(pdf, "calibrate", 1)[0][:5]
    info = mlflow.sklearn.log_model(
        r.model,
        name="model",
        input_example=xc1,
        code_paths=[os.path.dirname(brc.__file__)],
        registered_model_name=name,
        skops_trusted_types=TRUSTED,
    )
    Path(f"/Volumes/{a.catalog}/{a.schema}/raw/drift_monitor.json").write_text(r.monitor.to_json())

client = MlflowClient()
version = info.registered_model_version
client.set_registered_model_alias(name, "challenger", version)
print(json.dumps({"model": name, "version": version, "run_id": run.info.run_id,
                  "test_1": r.metrics["test_1"], "test_2_raw": r.metrics["test_2_raw"],
                  "test_2_pds": r.metrics["test_2_pds"]}, indent=2))
