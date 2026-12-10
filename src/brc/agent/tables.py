"""Explicit table contracts for B2. A write fails if the live table differs from the contract."""
from __future__ import annotations

import json
import re

KB_CHUNKS = [("chunk_id", "string"), ("doc_id", "string"), ("doc_type", "string"), ("effective_from", "string"),
             ("effective_to", "string"), ("section", "string"), ("status", "string"), ("text", "string"),
             ("title", "string"), ("version", "string")]
BATCH_RECORDS = [("batch_id", "string"), ("record_json", "string")]
APPROVAL_REQUESTS = [("request_id", "string"), ("batch_id", "string"), ("draft_json", "string"),
                     ("requested_by", "string"), ("submitted_by", "string"), ("submitted_at", "timestamp")]
APPROVAL_DECISIONS = [("decision_id", "string"), ("request_id", "string"), ("decision", "string"),
                      ("approver", "string"), ("reason", "string"), ("decided_at", "timestamp"),
                      # acceptance step and hash chain (added after the first version; see migration_statements)
                      ("meaning", "string"), ("draft_sha256", "string"), ("seq", "bigint"),
                      ("prev_hash", "string"), ("row_hash", "string")]
APPROVERS = [("email", "string"), ("added_at", "timestamp"), ("added_by", "string"),
             ("valid_from", "timestamp"), ("valid_to", "timestamp")]

CONTRACTS = {"kb_chunks": KB_CHUNKS, "batch_records": BATCH_RECORDS, "approval_requests": APPROVAL_REQUESTS,
             "approval_requests_eval": APPROVAL_REQUESTS, "approval_decisions": APPROVAL_DECISIONS,
             "approvers": APPROVERS}
APPEND_ONLY = ["approval_requests", "approval_requests_eval", "approval_decisions"]

# Delta keeps table history (the transaction log) for delta.logRetentionDuration (default 30 days) and keeps
# removed data files for delta.deletedFileRetentionDuration (default 7 days). The defaults are far too short for
# an audit trail: DESCRIBE HISTORY would forget the SET TBLPROPERTIES / rewrite evidence after 30 days.
# 10 years is a stand-in; the real value is the client's record-retention period.
RETENTION = "interval 3650 days"
APPEND_ONLY_PROPS = {"delta.appendOnly": "true", "delta.enableChangeDataFeed": "true",
                      "delta.logRetentionDuration": RETENTION, "delta.deletedFileRetentionDuration": RETENTION}


def table_props(name: str) -> dict[str, str]:
    """Delta table properties for a table, from its contract."""
    if name in APPEND_ONLY:
        return dict(APPEND_ONLY_PROPS)
    if name in ("kb_chunks", "approvers"):
        return {"delta.enableChangeDataFeed": "true"}
    return {}


def migration_statements(fq: str, name: str, actual: list[tuple[str, str]]) -> list[str]:
    """ALTER statements that bring an older table up to its contract by ADDING columns at the end only.

    Adding a column is metadata only: it is allowed on an append-only table and rewrites no row. Anything other than
    'the table is a strict prefix of the contract' returns [] and check_schema will then fail loudly.
    """
    want = CONTRACTS[name]
    got = [(c, t.lower()) for c, t in actual]
    if len(got) < len(want) and got == want[:len(got)]:
        cols = ", ".join(f"{c} {t.upper()}" for c, t in want[len(got):])
        return [f"ALTER TABLE {fq}.{name} ADD COLUMNS ({cols})"]
    return []


class SchemaMismatch(Exception):
    pass


def ddl(name: str) -> str:
    cols = ", ".join(f"{c} {t.upper()}" for c, t in CONTRACTS[name])
    return f"({cols})"


def check_schema(name: str, actual: list[tuple[str, str]]) -> None:
    """actual: [(column, type)] from DESCRIBE TABLE (partition and comment rows already removed)."""
    want = CONTRACTS[name]
    got = [(c, t.lower()) for c, t in actual]
    if got != want:
        raise SchemaMismatch(f"{name}: table has {got}, contract is {want}. Migrate on purpose; "
                             "the job will not change the schema.")


REWRITE_OPS = {"UPDATE", "DELETE", "MERGE", "TRUNCATE", "RESTORE", "REPLACE TABLE", "CREATE OR REPLACE TABLE",
               "OPTIMIZE_REWRITE", "UNSET TBLPROPERTIES"}
REWRITE_PREFIXES = ("REPLACE TABLE", "CREATE OR REPLACE TABLE")  # also the "... AS SELECT" variants


def _is_rewrite(op: str, params) -> bool:
    """params: operationParameters as a dict (Spark) or as text (the SQL API returns the map as JSON text)."""
    o = op.strip().upper()
    blob = (json.dumps(params) if isinstance(params, dict) else str(params or "")).lower()
    if o in REWRITE_OPS or o.startswith(REWRITE_PREFIXES):
        return True
    if o == "WRITE" and re.search(r"mode\W+overwrite", blob):
        return True  # INSERT OVERWRITE / mode("overwrite")
    if o == "SET TBLPROPERTIES":
        return bool(re.search(r"delta\.appendonly\W+false", blob))  # switching append-only off, even briefly
    return False


def check_history(operations: list) -> list[str]:
    """Return the entries in a table's DESCRIBE HISTORY that rewrite or remove rows, or switch append-only off.
    Each entry is an operation name or an (operation, operationParameters) pair; pass the pairs, because an
    overwrite is logged as a plain WRITE and only its parameters show it (re-audit 2b M4). Empty list = append-only.
    """
    bad = []
    for e in operations:
        op, params = (e, None) if isinstance(e, str) else (e[0], e[1])
        if _is_rewrite(op, params):
            bad.append(op)
    return bad
