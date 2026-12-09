# Databricks notebook source
"""Score tablets with the UC `champion` model and write predictions plus T2/Q flags to gold.

Scores the test split of both instruments as delivered. Instrument 2 is scored without
transfer on purpose: this is the drift event the T2/Q flags must catch.
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")


import mlflow
import numpy as np
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from brc.drift import DriftMonitor

spark = SparkSession.builder.getOrCreate()
mlflow.set_registry_uri("databricks-uc")
name = f"{a.catalog}.{a.schema}.tablet_assay_pls"
uri = f"models:/{name}@champion"
model = mlflow.sklearn.load_model(uri)
version = mlflow.MlflowClient().get_model_version_by_alias(name, "champion").version
monitor = DriftMonitor.from_json(
    open(f"/Volumes/{a.catalog}/{a.schema}/raw/drift_monitor.json").read()
)

pdf = spark.table(f"{a.catalog}.{a.schema}.silver_spectra").filter("split = 'test'").toPandas()
X = np.vstack(pdf["spectrum"].map(np.asarray).to_numpy())
t2, q, f_t2, f_q = monitor.flags(X, 99)
_, _, f_t2_95, f_q_95 = monitor.flags(X, 95)
out = pd.DataFrame(
    {
        "tablet_id": pdf["tablet_id"],
        "instrument": pdf["instrument"],
        "assay_pred": np.asarray(model.predict(X)).ravel(),
        "assay_ref": pdf["assay"],
        "t2": t2,
        "q": q,
        "t2_flag_95": f_t2_95,
        "q_flag_95": f_q_95,
        "t2_flag_99": f_t2,
        "q_flag_99": f_q,
        "model_name": name,
        "model_version": str(version),
    }
)
out["drift_flag_99"] = out["t2_flag_99"] | out["q_flag_99"]
sdf = spark.createDataFrame(out).withColumn("scored_at", F.current_timestamp())
sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(
    f"{a.catalog}.{a.schema}.gold_predictions"
)
summary = out.groupby("instrument").agg(
    n=("tablet_id", "size"),
    flag_rate_99=("drift_flag_99", "mean"),
    rmsep=(
        "assay_pred",
        lambda s: float(np.sqrt(np.mean((s - out.loc[s.index, "assay_ref"]) ** 2))),
    ),
)
print(summary)
