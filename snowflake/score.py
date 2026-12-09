"""Batch-score the test split (both instruments) with the registry model into CURATED.PREDICTIONS.

Instrument 2 is scored with no calibration transfer, on purpose (same as B1 on Databricks):
it is the drift event the T2/Q flags must catch. Scoring runs inside the warehouse via
MODEL VERSION RUN; no data leaves Snowflake.
"""

from __future__ import annotations

import sys
import time

from conn import session
from snowflake.ml.registry import Registry
from snowflake.snowpark import functions as F

version = sys.argv[1] if len(sys.argv) > 1 else "V1"
s = session(role="BRC_ROLE", warehouse="BRC_WH", database="BRC", schema="CURATED")
mv = (
    Registry(session=s, database_name="BRC", schema_name="ML")
    .get_model("TABLET_ASSAY_PLS")
    .version(version)
)

t0 = time.time()
src = (
    s.table("CURATED.TABLET_DATASET")
    .filter("split = 'test'")
    .select("TABLET_ID", "INSTRUMENT", "SPLIT", "ASSAY", "SPECTRUM")
)
out = mv.run(src, function_name="predict")
res = out.select(
    "TABLET_ID",
    "INSTRUMENT",
    "SPLIT",
    F.col("ASSAY").alias("ASSAY_REF"),
    "ASSAY_PRED",
    "T2",
    "Q",
    "T2_FLAG_95",
    "Q_FLAG_95",
    "T2_FLAG_99",
    "Q_FLAG_99",
    (F.col("T2_FLAG_99") | F.col("Q_FLAG_99")).alias("DRIFT_FLAG_99"),
    F.lit("TABLET_ASSAY_PLS").alias("MODEL_NAME"),
    F.lit(version).alias("MODEL_VERSION"),
    F.current_timestamp().alias("SCORED_AT"),
)
res.write.mode("overwrite").save_as_table("CURATED.PREDICTIONS")
print(f"scored {s.table('CURATED.PREDICTIONS').count()} rows in {time.time() - t0:.1f} s")

for r in s.sql("""
  SELECT INSTRUMENT, COUNT(*) n,
         ROUND(SQRT(AVG(POW(ASSAY_PRED - ASSAY_REF, 2))), 3) rmsep,
         ROUND(AVG(ASSAY_PRED - ASSAY_REF), 3) bias,
         ROUND(1 - SUM(POW(ASSAY_PRED - ASSAY_REF, 2)) / SUM(POW(ASSAY_REF - m.mu, 2)), 3) r2,
         ROUND(100 * AVG(IFF(DRIFT_FLAG_99, 1, 0)), 1) flag_pct_99,
         ROUND(100 * AVG(IFF(T2_FLAG_99, 1, 0)), 1) t2_pct_99,
         ROUND(100 * AVG(IFF(Q_FLAG_99, 1, 0)), 1) q_pct_99
  FROM CURATED.PREDICTIONS p,
       (SELECT AVG(ASSAY_REF) mu FROM CURATED.PREDICTIONS WHERE INSTRUMENT = 1) m
  GROUP BY INSTRUMENT ORDER BY 1""").collect():
    print(r)
