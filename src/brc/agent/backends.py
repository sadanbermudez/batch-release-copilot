"""Backends behind the tools: local files (tests, offline) and Databricks (UC tables, Vector Search)."""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid

from . import corpus

CLIENT_FILTERS = ("as_of", "closed_before")  # date-window filters applied after retrieval


def _match(chunk: dict, f: dict) -> bool:
    for k, v in f.items():
        if k == "as_of":  # version in force on day v
            if not (chunk["effective_from"] <= v and (chunk["effective_to"] is None or v < chunk["effective_to"])):
                return False
        elif k == "closed_before":  # closed deviation reports known on day v (effective_to = closed date)
            if not (chunk["effective_to"] and chunk["effective_to"] < v):
                return False
        elif chunk.get(k) != v:
            return False
    return True


class LocalBackend:
    """Files on disk + BM25. Approval queue is a list in memory (and optional JSONL)."""

    name = "local"

    def __init__(self, root=None):
        self.chunks = corpus.load_chunks(root)
        self.bm25 = corpus.BM25([c["text"] for c in self.chunks])
        self.batches = corpus.load_batches(root)
        self.pool = corpus.load_pool(root)
        self.queue: list[dict] = []

    def search(self, query: str, filters: dict, k: int = 4) -> list[dict]:
        sc = self.bm25.scores(query)
        ranked = sorted(zip(sc, self.chunks, strict=True), key=lambda x: -x[0])
        return [dict(c, score=round(s, 3)) for s, c in ranked if s > 0 and _match(c, filters)][:k]

    def get_batch(self, batch_id: str) -> dict | None:
        return self.batches.get(batch_id)

    def soft_sensor(self, tablet_ids: list[str], instrument: int) -> list[dict]:
        rows = []
        for t in tablet_ids:
            for inst in (str(instrument),):
                r = self.pool.get(f"{t}|{inst}")
                if r:
                    rows.append({"tablet_id": t, "instrument": int(inst), "t2": float(r["t2"]), "q": float(r["q"]),
                                 "drift_flag_99": r["drift_flag_99"] == "true"})
        return rows

    def enqueue(self, row: dict) -> str:
        row = dict(row, request_id=str(uuid.uuid4()), status="PENDING")
        self.queue.append(row)
        return row["request_id"]


class DatabricksBackend:
    """UC Delta tables via SQL warehouse, Vector Search via REST. Auth: SDK default or profile."""

    name = "databricks"

    def __init__(self, catalog="workspace", schema="brc", warehouse_id=None, index=None,
                 queue_table="approval_requests", profile=None):
        from databricks.sdk import WorkspaceClient
        self.w = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
        self.fq = f"{catalog}.{schema}"
        self.wh = warehouse_id or os.environ.get("BRC_WAREHOUSE_ID", "")
        if not self.wh:
            raise RuntimeError("BRC_WAREHOUSE_ID is not set (SQL warehouse id; set it in the environment or app.yaml).")
        self.index = index or f"{self.fq}.kb_chunks_index"
        self.queue_table = f"{self.fq}.{queue_table}"

    def _sql(self, stmt: str, params: dict | None = None):
        import time

        from databricks.sdk.service.sql import StatementParameterListItem as P
        plist = [P(name=k, value=None if v is None else str(v)) for k, v in (params or {}).items()]
        r = self.w.statement_execution.execute_statement(
            warehouse_id=self.wh, statement=stmt, parameters=plist or None, wait_timeout="50s")
        while r.status.state.value in ("PENDING", "RUNNING"):
            time.sleep(1.0)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if r.status.state.value != "SUCCEEDED":
            raise RuntimeError(f"SQL failed: {r.status.error}")
        cols = [c.name for c in r.manifest.schema.columns] if r.manifest and r.manifest.schema else []
        return [dict(zip(cols, row, strict=True)) for row in (r.result.data_array or [])] if r.result else []

    def search(self, query: str, filters: dict, k: int = 4) -> list[dict]:
        f = {x: v for x, v in filters.items() if x not in CLIENT_FILTERS}
        client = {x: v for x, v in filters.items() if x in CLIENT_FILTERS}
        body = {"query_text": query, "num_results": k * 4 if client else k, "query_type": "HYBRID",
                "columns": ["chunk_id", "doc_id", "doc_type", "version", "status", "effective_from", "effective_to",
                            "section", "title", "text"]}
        if f:
            body["filters_json"] = json.dumps(f)
        res = self.w.api_client.do("POST", f"/api/2.0/vector-search/indexes/{self.index}/query", body=body)
        cols = [c["name"] for c in res["manifest"]["columns"]]
        rows = [dict(zip(cols, r, strict=False)) for r in res["result"]["data_array"]]
        out = []
        for r in rows:
            score = r.pop("score", None)
            r = {c: r.get(c) for c in ["chunk_id", "doc_id", "doc_type", "version", "status", "effective_from",
                                       "effective_to", "section", "title", "text"]}
            if client and not _match(r, client):
                continue
            out.append(dict(r, score=score))
        return out[:k]

    def get_batch(self, batch_id: str) -> dict | None:
        rows = self._sql(f"SELECT record_json FROM {self.fq}.batch_records WHERE batch_id = :b", {"b": batch_id})
        return json.loads(rows[0]["record_json"]) if rows else None

    def soft_sensor(self, tablet_ids: list[str], instrument: int) -> list[dict]:
        if not tablet_ids:
            return []
        names = {f"t{i}": t for i, t in enumerate(tablet_ids)}
        ph = ", ".join(f":{n}" for n in names)
        rows = self._sql(
            f"SELECT tablet_id, instrument, t2, q, drift_flag_99 FROM {self.fq}.gold_predictions "
            f"WHERE tablet_id IN ({ph}) AND instrument = :inst", {**names, "inst": instrument})
        return [{"tablet_id": r["tablet_id"], "instrument": int(r["instrument"]), "t2": float(r["t2"]),
                 "q": float(r["q"]), "drift_flag_99": str(r["drift_flag_99"]).lower() == "true"} for r in rows]

    def enqueue(self, row: dict) -> str:
        rid = str(uuid.uuid4())
        self._sql(
            f"INSERT INTO {self.queue_table} (request_id, batch_id, draft_json, requested_by, submitted_by, submitted_at) "
            "VALUES (:r, :b, :d, :q, :s, current_timestamp())",
            {"r": rid, "b": row["batch_id"], "d": row["draft_json"],
             "q": row["requested_by"], "s": "service:deviation-agent"})
        return rid


class DeferredQueueBackend(DatabricksBackend):
    """Reads like DatabricksBackend but WRITES NOTHING and KEEPS NOTHING between calls.

    The serving endpoint's automatic identity cannot (and should not) insert into approval_requests, and the
    endpoint returns no queue row: the signed-in person starts the request in the App ("Request QA approval"),
    which records it with requested_by = that person. No state lives on this object, so one caller's draft can
    never reach another caller (re-audit N1).
    """

    name = "databricks-deferred"

    def enqueue(self, row: dict) -> str:
        return str(uuid.uuid4())  # a placeholder id only; nothing is stored. The response says NOT_SUBMITTED.


def request_insert(fq: str):
    """SQL the App runs to record a request prepared by the agent. requested_by comes from the proxy header."""
    return (f"INSERT INTO {fq}.approval_requests (request_id, batch_id, draft_json, requested_by, submitted_by, "
            "submitted_at) VALUES (:r, :b, :d, :q, :s, current_timestamp())")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
