# Databricks notebook source
"""Build the B2 knowledge base: chunk table, batch records, approval tables, Vector Search index.

Reads the synthetic corpus from the UC volume, writes
  kb_chunks (Delta, change data feed on), batch_records, approval_queue, approval_audit
and creates a Delta Sync Vector Search index with managed embeddings (databricks-gte-large-en).
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")
dbutils.widgets.text("endpoint", "brc-vs")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")
    endpoint = dbutils.widgets.get("endpoint")


import json
import time

from pyspark.sql import SparkSession

from brc.agent import corpus

spark = SparkSession.builder.getOrCreate()
fq = lambda t: f"{a.catalog}.{a.schema}.{t}"  # noqa: E731
root = f"/Volumes/{a.catalog}/{a.schema}/raw/synthetic"

chunks = corpus.load_chunks(root)
spark.createDataFrame(chunks).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fq("kb_chunks"))
spark.sql(f"ALTER TABLE {fq('kb_chunks')} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

batches = corpus.load_batches(root)
rows = [(k, json.dumps(v)) for k, v in batches.items()]
spark.createDataFrame(rows, "batch_id string, record_json string").write.mode("overwrite").option(
    "overwriteSchema", "true").saveAsTable(fq("batch_records"))

for t in ("approval_queue", "approval_audit"):
    pass
spark.sql(f"""CREATE TABLE IF NOT EXISTS {fq('approval_queue')} (
  request_id STRING, batch_id STRING, status STRING, draft_json STRING, submitted_by STRING,
  submitted_at TIMESTAMP, decided_by STRING, decided_at TIMESTAMP, decision_reason STRING)""")
spark.sql(f"""CREATE TABLE IF NOT EXISTS {fq('approval_queue_eval')} (
  request_id STRING, batch_id STRING, status STRING, draft_json STRING, submitted_by STRING,
  submitted_at TIMESTAMP, decided_by STRING, decided_at TIMESTAMP, decision_reason STRING)""")
spark.sql(f"""CREATE TABLE IF NOT EXISTS {fq('approval_audit')} (
  audit_id STRING, request_id STRING, action STRING, approver STRING, reason STRING, acted_at TIMESTAMP)""")
print("chunks", len(chunks), "batches", len(batches))

from databricks.vector_search.client import VectorSearchClient

vsc = VectorSearchClient(disable_notice=True)
idx = fq("kb_chunks_index")
try:
    vsc.get_index(a.endpoint, idx)
    print("index exists, syncing")
    vsc.get_index(a.endpoint, idx).sync()
except Exception:
    vsc.create_delta_sync_index(
        endpoint_name=a.endpoint, index_name=idx, source_table_name=fq("kb_chunks"), primary_key="chunk_id",
        pipeline_type="TRIGGERED", embedding_source_column="text",
        embedding_model_endpoint_name="databricks-gte-large-en")
for _ in range(60):
    st = vsc.get_index(a.endpoint, idx).describe().get("status", {})
    print(st.get("detailed_state"), st.get("indexed_row_count"))
    if st.get("ready") and st.get("indexed_row_count", 0) >= len(chunks):
        break
    time.sleep(20)
