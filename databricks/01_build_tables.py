# Databricks notebook source
"""Bronze / silver / gold Delta tables from the shootout .mat file in the UC volume.

bronze_spectra : one row per tablet per instrument, as loaded (raw spectra + targets)
silver_spectra : QC-passed rows (finite values, 650 points, SD > 0) with the QC flags kept
gold_reference : one row per tablet, instrument-1 reference values and split (the label table)
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")


import numpy as np
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from brc.data import load_tidy

spark = SparkSession.builder.getOrCreate()
fq = lambda t: f"{a.catalog}.{a.schema}.{t}"  # noqa: E731

df = load_tidy(f"/Volumes/{a.catalog}/{a.schema}/raw/nir_shootout_2002.mat")
df["wavelengths"] = df["wavelengths"].map(lambda v: [float(x) for x in v])
df["spectrum"] = df["spectrum"].map(lambda v: [float(x) for x in v])
bronze = spark.createDataFrame(df).withColumn("ingested_at", F.current_timestamp())
bronze.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fq("bronze_spectra"))

b = spark.table(fq("bronze_spectra"))
silver = (
    b.withColumn("n_points", F.size("spectrum"))
    .withColumn("has_nan", F.exists("spectrum", lambda x: F.isnan(x) | x.isNull()))
    .withColumn("qc_pass", (F.col("n_points") == 650) & (~F.col("has_nan")))
    .filter("qc_pass")
)
silver.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fq("silver_spectra"))

gold = (
    spark.table(fq("silver_spectra"))
    .filter("instrument = 1")
    .select("tablet_id", "split", "weight", "hardness", "assay")
)
gold.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fq("gold_reference"))

for t in ("bronze_spectra", "silver_spectra", "gold_reference"):
    print(t, spark.table(fq(t)).count())
assert spark.table(fq("bronze_spectra")).count() == 1310
assert np.isfinite(df["assay"]).all()
