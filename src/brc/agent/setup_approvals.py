"""One-time and repeatable setup of the approval tables: create, migrate, properties, approver seed, grants.

`sql(statement, params=None) -> list[dict]` is any callable: the SQL warehouse (scripts/setup_approvals.py) or Spark
(databricks/04_build_kb.py). No e-mail address is hard-coded: the seed is placeholder role accounts. A real
deployment loads its approvers from the client's role system (see docs/security/fixes.md, item M5).
"""
from __future__ import annotations

from . import tables
from .identity import normalise_identity

PLACEHOLDER_APPROVERS = ["qa.approver.1@example.com", "qa.approver.2@example.com"]


def ensure_table(sql, fq: str, name: str) -> list[str]:
    """Create the table from its contract if missing, migrate an older one by adding columns, set properties.

    Returns the statements it ran beyond CREATE. Fails (SchemaMismatch) if the schema still differs afterwards.
    """
    props = tables.table_props(name)
    tp = ", ".join(f"{k} = '{v}'" if k.endswith("Duration") else f"{k} = {v}" for k, v in props.items())
    sql(f"CREATE TABLE IF NOT EXISTS {fq}.{name} {tables.ddl(name)}" + (f" TBLPROPERTIES ({tp})" if tp else ""))
    actual: list[tuple[str, str]] = []
    for r in sql(f"DESCRIBE TABLE {fq}.{name}"):
        if not r["col_name"] or r["col_name"].startswith("#"):
            break
        actual.append((r["col_name"], r["data_type"]))
    ran = tables.migration_statements(fq, name, actual)
    for stmt in ran:
        sql(stmt)
    if ran:
        actual = [(c, t.lower()) for c, t in tables.CONTRACTS[name]]
    tables.check_schema(name, actual)
    if tp:
        sql(f"ALTER TABLE {fq}.{name} SET TBLPROPERTIES ({tp})")
        ran.append(f"SET TBLPROPERTIES ({tp})")
    if name == "approvers":
        sql(f"UPDATE {fq}.approvers SET valid_from = added_at WHERE valid_from IS NULL")
    return ran


def seed_approvers(sql, fq: str, emails=None, by: str = "setup_approvals") -> list[str]:
    """Insert approvers that are not there yet, valid from now, no end. Returns the emails inserted."""
    added = []
    for e in emails or PLACEHOLDER_APPROVERS:
        e = normalise_identity(e)
        if sql(f"SELECT 1 AS x FROM {fq}.approvers WHERE lower(trim(email)) = :e", {"e": e}):
            continue
        sql(f"INSERT INTO {fq}.approvers VALUES (:e, current_timestamp(), :by, current_timestamp(), NULL)",
            {"e": e, "by": by})
        added.append(e)
    return added


def revoke_approver(sql, fq: str, email: str) -> None:
    """End an approver's validity now. Takes effect at the next decision (checked in the decision INSERT)."""
    sql(f"UPDATE {fq}.approvers SET valid_to = current_timestamp() "
        "WHERE lower(trim(email)) = :e AND valid_to IS NULL", {"e": normalise_identity(email)})


def grant_statements(fq: str, app_principal: str, agent_principal: str) -> list[str]:
    """Least-privilege grants. App: reads, plus writes ONLY to approval_decisions. Agent: writes ONLY to
    approval_requests (+ the eval copy). Unity Catalog has no INSERT-only grant: MODIFY includes UPDATE and DELETE,
    which delta.appendOnly rejects on the two approval tables. `approvers` is read-only for both."""
    a, g = f"`{app_principal}`", f"`{agent_principal}`"
    reads = ["batch_records", "gold_predictions", "kb_chunks", "approvers", "approval_requests", "approval_decisions",
             "approval_status_v"]
    out = [f"REVOKE MODIFY ON TABLE {fq}.approval_requests FROM {a}",
           f"REVOKE MODIFY ON TABLE {fq}.approvers FROM {a}"]
    out += [f"GRANT SELECT ON TABLE {fq}.{t} TO {a}" for t in reads]
    out.append(f"GRANT MODIFY ON TABLE {fq}.approval_decisions TO {a}")
    out += [f"REVOKE MODIFY ON TABLE {fq}.approval_decisions FROM {g}", f"REVOKE MODIFY ON TABLE {fq}.approvers FROM {g}"]
    out += [f"GRANT SELECT ON TABLE {fq}.{t} TO {g}" for t in ("batch_records", "gold_predictions", "kb_chunks")]
    out += [f"GRANT MODIFY ON TABLE {fq}.{t} TO {g}" for t in ("approval_requests", "approval_requests_eval")]
    return out
