# Databricks notebook source
"""Build the B2 knowledge base: chunk table, batch records, approval tables, Vector Search index.

Reads the synthetic corpus from the UC volume and writes
  kb_chunks (change data feed on), batch_records           : overwritten, but only if the live schema equals the contract
  approval_requests, approval_decisions                      : append-only (delta.appendOnly), change data feed on
  approval_requests_eval, approvers, view approval_status_v
and creates a Delta Sync Vector Search index with managed embeddings (databricks-gte-large-en).
Schemas are explicit (brc.agent.tables). A table that differs from its contract makes the job fail.
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")
dbutils.widgets.text("endpoint", "brc-vs")
dbutils.widgets.text("corpus_root", "")  # default: /Volumes/<catalog>/<schema>/raw/synthetic
dbutils.widgets.text("kb_only", "false")  # "true": rebuild kb_chunks, batch_records and the index only
dbutils.widgets.text("approver_email", "<email>")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")
    endpoint = dbutils.widgets.get("endpoint")
    approver = dbutils.widgets.get("approver_email").strip().lower()


import json
import time

from pyspark.sql import SparkSession

from brc.agent import corpus, tables

spark = SparkSession.builder.getOrCreate()
fq = lambda t: f"{a.catalog}.{a.schema}.{t}"  # noqa: E731
root = dbutils.widgets.get("corpus_root") or f"/Volumes/{a.catalog}/{a.schema}/raw/synthetic"


def ensure(name):
    """Create the table from its contract if missing; otherwise fail unless the schema matches exactly."""
    props = []
    if name in tables.APPEND_ONLY:
        props.append("delta.appendOnly = true")
    if name in tables.APPEND_ONLY or name == "kb_chunks":
        props.append("delta.enableChangeDataFeed = true")
    tp = f" TBLPROPERTIES ({', '.join(props)})" if props else ""
    spark.sql(f"CREATE TABLE IF NOT EXISTS {fq(name)} {tables.ddl(name)}{tp}")
    rows = spark.sql(f"DESCRIBE TABLE {fq(name)}").collect()
    actual = []
    for r in rows:
        if r.col_name.startswith("#") or not r.col_name:
            break
        actual.append((r.col_name, r.data_type))
    tables.check_schema(name, actual)


KB_ONLY = dbutils.widgets.get("kb_only").lower() == "true"
for t in (["kb_chunks", "batch_records"] if KB_ONLY else tables.CONTRACTS):
    ensure(t)

chunks = corpus.load_chunks(root)
cols = [c for c, _ in tables.KB_CHUNKS]
spark.createDataFrame([{c: ch.get(c) for c in cols} for ch in chunks], schema=", ".join(
    f"{c} {t}" for c, t in tables.KB_CHUNKS)).select(*cols).write.insertInto(fq("kb_chunks"), overwrite=True)

batches = corpus.load_batches(root)
rows = [(k, json.dumps(v)) for k, v in batches.items()]
spark.createDataFrame(rows, "batch_id string, record_json string").select("batch_id", "record_json").write.insertInto(
    fq("batch_records"), overwrite=True)

if not KB_ONLY and spark.table(fq("approvers")).count() == 0:
    spark.sql(f"INSERT INTO {fq('approvers')} VALUES ('{a.approver}', current_timestamp(), 'build_kb job')")

if not KB_ONLY:
    spark.sql(f"""CREATE OR REPLACE VIEW {fq('approval_status_v')} AS
SELECT r.request_id, r.batch_id, r.draft_json, r.requested_by, r.submitted_by, r.submitted_at,
       COALESCE(d.decision, 'PENDING') AS status, d.approver, d.reason, d.decided_at
FROM {fq('approval_requests')} r LEFT JOIN {fq('approval_decisions')} d ON d.request_id = r.request_id""")

# append-only proof: nothing in the history of these tables rewrites rows
for t in tables.APPEND_ONLY:
    ops = [r.operation for r in spark.sql(f"DESCRIBE HISTORY {fq(t)}").collect()]
    bad = tables.check_history(ops)
    print(t, "history ops:", sorted(set(ops)), "rewrites:", bad)
    assert not bad, f"{t} was rewritten: {bad}"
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
