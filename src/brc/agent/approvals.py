"""Approval rules, enforced on the server side of the App. The agent never imports this module."""
from __future__ import annotations

import uuid


class Forbidden(Exception):
    """Raised when a request must be refused (HTTP 401/403 in a web framework)."""

    def __init__(self, msg: str, status: int = 403):
        super().__init__(msg)
        self.status = status


def identity_from_headers(headers) -> str:
    """The signed-in user, from the header the Databricks Apps proxy sets. No fallback: no header, no access."""
    who = (headers.get("X-Forwarded-Email") or headers.get("x-forwarded-email") or "").strip().lower()
    if not who or "@" not in who:
        raise Forbidden("No signed-in user was forwarded by the proxy. Access refused.", 401)
    return who


class MemoryStore:
    """In-memory store with the same rules as the SQL store. Used in tests."""

    def __init__(self, approvers=(), requests=()):
        self.approvers = {a.lower() for a in approvers}
        self.requests = {r["request_id"]: dict(r) for r in requests}
        self.decisions: list[dict] = []

    def is_approver(self, email):
        return email in self.approvers

    def get_request(self, rid):
        return self.requests.get(rid)

    def has_decision(self, rid):
        return any(d["request_id"] == rid for d in self.decisions)

    def insert_decision(self, row) -> bool:
        if self.has_decision(row["request_id"]):
            return False
        self.decisions.append(row)
        return True


class SqlStore:
    """SQL store. The final INSERT repeats every rule, so a bug above this layer cannot bypass them."""

    def __init__(self, sql, fq):
        self.sql, self.fq = sql, fq

    def is_approver(self, email):
        return bool(self.sql(f"SELECT 1 AS x FROM {self.fq}.approvers WHERE lower(email) = :e", {"e": email}))

    def get_request(self, rid):
        r = self.sql(f"SELECT request_id, requested_by, submitted_by FROM {self.fq}.approval_requests "
                     "WHERE request_id = :r", {"r": rid})
        return r[0] if r else None

    def has_decision(self, rid):
        return bool(self.sql(f"SELECT 1 AS x FROM {self.fq}.approval_decisions WHERE request_id = :r", {"r": rid}))

    def insert_decision(self, row) -> bool:
        self.sql(
            f"INSERT INTO {self.fq}.approval_decisions "
            "SELECT :id, r.request_id, :d, :u, :why, current_timestamp() "
            f"FROM {self.fq}.approval_requests r WHERE r.request_id = :r "
            "AND lower(coalesce(r.requested_by, '')) <> :u AND lower(coalesce(r.submitted_by, '')) <> :u "
            f"AND EXISTS (SELECT 1 FROM {self.fq}.approvers a WHERE lower(a.email) = :u) "
            f"AND NOT EXISTS (SELECT 1 FROM {self.fq}.approval_decisions x WHERE x.request_id = r.request_id)",
            {"id": row["decision_id"], "d": row["decision"], "u": row["approver"], "why": row["reason"],
             "r": row["request_id"]})
        return self.has_decision(row["request_id"])


def decide(store, user: str, request_id: str, decision: str, reason: str) -> dict:
    """Record one approve or reject decision. Raises Forbidden if any rule fails."""
    if decision not in ("APPROVED", "REJECTED"):
        raise Forbidden("Decision must be APPROVED or REJECTED.", 400)
    if not (reason or "").strip():
        raise Forbidden("A reason is required.", 400)
    user = (user or "").strip().lower()
    if not user:
        raise Forbidden("No signed-in user.", 401)
    if not store.is_approver(user):
        raise Forbidden(f"{user} is not on the approver list.", 403)
    req = store.get_request(request_id)
    if req is None:
        raise Forbidden("Unknown request.", 404)
    if user in {(req.get("requested_by") or "").lower(), (req.get("submitted_by") or "").lower()}:
        raise Forbidden("The requester cannot decide their own request.", 403)
    if store.has_decision(request_id):
        raise Forbidden("This request already has a decision. Decisions are never changed.", 409)
    row = {"decision_id": str(uuid.uuid4()), "request_id": request_id, "decision": decision, "approver": user,
           "reason": reason.strip()}
    if not store.insert_decision(row):
        raise Forbidden("Decision was not recorded (rule check failed in the database).", 409)
    return row
