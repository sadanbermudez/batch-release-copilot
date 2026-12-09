# Databricks notebook source
"""Run the frozen eval inside Databricks (serverless) and write per-case rows to workspace.brc.eval_results.

Deterministic scorers only (the LLM judge and mlflow.genai.evaluate run from eval/run_eval.py).
Cases are read from the UC volume copy of eval/cases/cases.jsonl.
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")
dbutils.widgets.text("endpoint", "databricks-qwen3-next-80b-a3b-instruct")
dbutils.widgets.text("limit", "0")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")
    endpoint = dbutils.widgets.get("endpoint")
    limit = int(dbutils.widgets.get("limit"))


import json
import statistics as st
from concurrent.futures import ThreadPoolExecutor

from pyspark.sql import SparkSession

from brc.agent.agent import investigate
from brc.agent.backends import DatabricksBackend
from brc.agent.scorers import score_case

spark = SparkSession.builder.getOrCreate()
cases = [json.loads(x) for x in open(f"/Volumes/{a.catalog}/{a.schema}/raw/eval/cases.jsonl")]
if a.limit:
    cases = cases[: a.limit]
backend = DatabricksBackend(a.catalog, a.schema, queue_table="approval_requests_eval")


def run(c):
    out = investigate(f"Batch {c['batch_id']} (detected {c['detected_on']}): {c['deviation_description']}",
                      backend, a.endpoint)
    s = score_case(out, c)
    return (c["case_id"], a.endpoint, c["expected_category"],
            out["hypotheses"][0]["root_cause_category"] if out["hypotheses"] else None,
            float(s["det_score"]), float(out["meta"]["latency_s"]), int(out["meta"]["input_tokens"]),
            int(out["meta"]["output_tokens"]), out["approval"]["status"])


with ThreadPoolExecutor(3) as ex:
    rows = list(ex.map(run, cases))
schema = ("case_id string, endpoint string, expected string, got string, det_score double, latency_s double, "
          "in_tokens int, out_tokens int, approval string")
spark.createDataFrame(rows, schema).write.mode("append").saveAsTable(f"{a.catalog}.{a.schema}.eval_results")
print("det_score", st.mean(r[4] for r in rows), "n", len(rows))
