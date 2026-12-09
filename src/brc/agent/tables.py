"""Explicit table contracts for B2. A write fails if the live table differs from the contract."""
from __future__ import annotations

KB_CHUNKS = [("chunk_id", "string"), ("doc_id", "string"), ("doc_type", "string"), ("effective_from", "string"),
             ("effective_to", "string"), ("section", "string"), ("status", "string"), ("text", "string"),
             ("title", "string"), ("version", "string")]
BATCH_RECORDS = [("batch_id", "string"), ("record_json", "string")]
APPROVAL_REQUESTS = [("request_id", "string"), ("batch_id", "string"), ("draft_json", "string"),
                     ("requested_by", "string"), ("submitted_by", "string"), ("submitted_at", "timestamp")]
APPROVAL_DECISIONS = [("decision_id", "string"), ("request_id", "string"), ("decision", "string"),
                      ("approver", "string"), ("reason", "string"), ("decided_at", "timestamp")]
APPROVERS = [("email", "string"), ("added_at", "timestamp"), ("added_by", "string")]

CONTRACTS = {"kb_chunks": KB_CHUNKS, "batch_records": BATCH_RECORDS, "approval_requests": APPROVAL_REQUESTS,
             "approval_requests_eval": APPROVAL_REQUESTS, "approval_decisions": APPROVAL_DECISIONS,
             "approvers": APPROVERS}
APPEND_ONLY = ["approval_requests", "approval_requests_eval", "approval_decisions"]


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
               "OPTIMIZE_REWRITE"}


def check_history(operations: list[str]) -> list[str]:
    """Return the operations in a table's DESCRIBE HISTORY that rewrite or remove rows. Empty list = append-only."""
    return [o for o in operations if o.upper() in REWRITE_OPS]
