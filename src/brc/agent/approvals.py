"""Approval rules, enforced on the server side of the App. The agent never imports this module.

What a decision row is: the acceptance of an AI DRAFT by a named, authorised reviewer, with the meaning of the
signature, a reason, the SHA-256 of the exact draft shown, a UTC time and a link to the previous decision (hash
chain). It is NOT a validated 21 CFR Part 11 electronic signature. The deviation record and its legal signature
live in the client QMS (e.g. Veeva); this app prepares it. See ADR 0004 and ADR 0009.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import uuid

from .identity import is_human_identity, normalise_identity

GENESIS = "GENESIS"
MEANINGS = {
    "APPROVED": "Reviewed and approved for submission to QMS",
    "REJECTED": "Reviewed and rejected: not for submission to QMS",
}
MAX_RETRIES = 3


class Forbidden(Exception):
    """Raised when a request must be refused (HTTP 401/403 in a web framework)."""

    def __init__(self, msg: str, status: int = 403):
        super().__init__(msg)
        self.status = status


def identity_from_headers(headers) -> str:
    """The signed-in user, from the header the Databricks Apps proxy sets. No fallback: no header, no access."""
    who = normalise_identity(headers.get("X-Forwarded-Email") or headers.get("x-forwarded-email") or "")
    if not is_human_identity(who):
        raise Forbidden("No signed-in user was forwarded by the proxy. Access refused.", 401)
    return who


# ---------- hashing and the decision chain ----------
def draft_sha256(draft_json: str | None) -> str:
    """SHA-256 of the stored draft text, exactly as stored in approval_requests.draft_json (UTF-8)."""
    return hashlib.sha256((draft_json or "").encode("utf-8")).hexdigest()


def canon_ts(ts) -> str:
    """One canonical UTC text form for a timestamp, whatever the SQL API or Python gave us."""
    if isinstance(ts, dt.datetime):
        d = ts if ts.tzinfo else ts.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    s = str(ts).strip().replace(" ", "T")
    m = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00|\+0000)?", s)
    if not m:
        raise ValueError(f"unrecognised timestamp {ts!r}")
    return f"{m.group(1)}.{(m.group(2) or '').ljust(6, '0')[:6]}Z"


def row_hash(prev_hash: str, row: dict) -> str:
    """Hash over every field that matters, in a fixed order, JSON-encoded so no field can run into the next."""
    payload = [prev_hash, int(row["seq"]), row["decision_id"], row["request_id"], row["decision"], row["approver"],
               row["reason"], row["meaning"], row["draft_sha256"], canon_ts(row["decided_at"])]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def verify_chain(rows: list[dict]) -> list[str]:
    """Check the decision hash chain. Returns a list of problems; an empty list means the chain is intact.

    Rows are those with a seq (decisions written after the chain was introduced). Detects an edited field, a
    deleted row, a reordered row, a forked chain (two rows with the same seq) and an inserted row.
    Cannot detect deletion of the newest rows (a truncated tail) unless the latest hash was recorded elsewhere:
    publish the head hash (see scripts/verify_decision_chain.py --print-head) to an independent place.
    """
    problems: list[str] = []
    rows = sorted(rows, key=lambda r: int(r["seq"]))
    prev, expect = GENESIS, 1
    for r in rows:
        seq = int(r["seq"])
        if seq != expect:
            problems.append(f"seq {seq}: expected {expect} (row missing, forked or reordered)")
            expect = seq
        if r.get("prev_hash") != prev:
            problems.append(f"seq {seq}: prev_hash does not match the previous row")
        try:
            want = row_hash(r.get("prev_hash") or "", r)
        except (KeyError, ValueError) as e:
            problems.append(f"seq {seq}: row unreadable ({e})")
            want = None
        if want is not None and want != r.get("row_hash"):
            problems.append(f"seq {seq}: row_hash does not match the row content (row was altered)")
        prev, expect = r.get("row_hash") or "", seq + 1
    return problems


# ---------- stores ----------
class MemoryStore:
    """In-memory store with the same rules as the SQL store. Used in tests."""

    def __init__(self, approvers=(), requests=()):
        # approvers: emails, or (email, valid_from, valid_to) tuples with aware datetimes / None
        self.approvers: dict[str, tuple] = {}
        for a in approvers:
            email, vf, vt = (a, None, None) if isinstance(a, str) else (a + (None, None))[:3]
            self.approvers[normalise_identity(email)] = (vf, vt)
        self.requests = {r["request_id"]: dict(r) for r in requests}
        self.decisions: list[dict] = []

    def is_approver(self, email, at=None):
        a = self.approvers.get(normalise_identity(email))
        if a is None:
            return False
        at = at or dt.datetime.now(dt.timezone.utc)
        vf, vt = a
        return (vf is None or vf <= at) and (vt is None or at < vt)

    def get_request(self, rid):
        return self.requests.get(rid)

    def has_decision(self, rid):
        return any(d["request_id"] == rid for d in self.decisions)

    def head(self):
        ch = [d for d in self.decisions if d.get("seq")]
        if not ch:
            return 0, GENESIS
        d = max(ch, key=lambda x: x["seq"])
        return d["seq"], d["row_hash"]

    def chain_rows(self):
        return [d for d in self.decisions if d.get("seq")]

    def insert_decision(self, row) -> bool:
        """True only if THIS decision (by decision_id) was written."""
        if self.has_decision(row["request_id"]) or self.head() != (row["seq"] - 1, row["prev_hash"]):
            return False
        self.decisions.append(dict(row))
        return any(d["decision_id"] == row["decision_id"] for d in self.decisions)


class SqlStore:
    """SQL store. The final INSERT repeats every rule, so a bug above this layer cannot bypass them."""

    COLS = ("decision_id", "request_id", "decision", "approver", "reason", "decided_at", "meaning", "draft_sha256",
            "seq", "prev_hash", "row_hash")

    def __init__(self, sql, fq):
        self.sql, self.fq = sql, fq

    def is_approver(self, email, at=None):
        return bool(self.sql(
            f"SELECT 1 AS x FROM {self.fq}.approvers a WHERE lower(trim(a.email)) = :e "
            "AND a.valid_from <= current_timestamp() AND (a.valid_to IS NULL OR a.valid_to > current_timestamp())",
            {"e": normalise_identity(email)}))

    def get_request(self, rid):
        r = self.sql(f"SELECT request_id, requested_by, submitted_by, draft_json FROM {self.fq}.approval_requests "
                     "WHERE request_id = :r", {"r": rid})
        return r[0] if r else None

    def has_decision(self, rid):
        return bool(self.sql(f"SELECT 1 AS x FROM {self.fq}.approval_decisions WHERE request_id = :r", {"r": rid}))

    def head(self):
        r = self.sql(f"SELECT seq, row_hash FROM {self.fq}.approval_decisions WHERE seq IS NOT NULL "
                     "ORDER BY seq DESC LIMIT 1")
        return (int(r[0]["seq"]), r[0]["row_hash"]) if r else (0, GENESIS)

    def chain_rows(self):
        cols = ", ".join(self.COLS)
        rows = self.sql(f"SELECT {cols} FROM {self.fq}.approval_decisions WHERE seq IS NOT NULL ORDER BY seq")
        return [dict(r, seq=int(r["seq"])) for r in rows]

    def insert_decision(self, row) -> bool:
        """Insert, then confirm that THIS decision_id exists. Another approver's row never counts as ours."""
        self.sql(
            f"INSERT INTO {self.fq}.approval_decisions ({', '.join(self.COLS)}) "
            "SELECT :id, r.request_id, :d, :u, :why, CAST(:t AS TIMESTAMP), :m, :h, CAST(:seq AS BIGINT), :prev, :rh "
            f"FROM {self.fq}.approval_requests r WHERE r.request_id = :r "
            "AND lower(trim(coalesce(r.requested_by, ''))) <> :u AND lower(trim(coalesce(r.submitted_by, ''))) <> :u "
            "AND sha2(r.draft_json, 256) = :h "
            f"AND EXISTS (SELECT 1 FROM {self.fq}.approvers a WHERE lower(trim(a.email)) = :u "
            "AND a.valid_from <= current_timestamp() AND (a.valid_to IS NULL OR a.valid_to > current_timestamp())) "
            f"AND NOT EXISTS (SELECT 1 FROM {self.fq}.approval_decisions x WHERE x.request_id = r.request_id) "
            f"AND (SELECT coalesce(max(y.seq), 0) FROM {self.fq}.approval_decisions y) = CAST(:seq AS BIGINT) - 1 "
            f"AND coalesce((SELECT max_by(z.row_hash, z.seq) FROM {self.fq}.approval_decisions z), 'GENESIS') = :prev",
            {"id": row["decision_id"], "d": row["decision"], "u": row["approver"], "why": row["reason"],
             "t": canon_ts(row["decided_at"]), "m": row["meaning"], "h": row["draft_sha256"], "seq": row["seq"],
             "prev": row["prev_hash"], "rh": row["row_hash"], "r": row["request_id"]})
        return bool(self.sql(f"SELECT 1 AS x FROM {self.fq}.approval_decisions WHERE decision_id = :id",
                             {"id": row["decision_id"]}))


def decide(store, user: str, request_id: str, decision: str, reason: str, *, meaning: str, confirm_identity: str,
           draft_hash: str, now: dt.datetime | None = None) -> dict:
    """Record one approve or reject decision as an e-signed acceptance step. Raises Forbidden if any rule fails.

    meaning:          the signature meaning shown to the user; must be the fixed text for this decision.
    confirm_identity: what the user re-typed as their identity; must equal the signed-in identity.
    draft_hash:       SHA-256 of the draft text the user was shown; must equal the stored draft's hash.
    """
    if decision not in MEANINGS:
        raise Forbidden("Decision must be APPROVED or REJECTED.", 400)
    if not (reason or "").strip():
        raise Forbidden("A reason is required.", 400)
    user = normalise_identity(user)
    if not user:
        raise Forbidden("No signed-in user.", 401)
    if normalise_identity(confirm_identity) != user:
        raise Forbidden("Signature refused: the re-entered identity does not match the signed-in user.", 403)
    if (meaning or "") != MEANINGS[decision]:
        raise Forbidden("Signature refused: the meaning of the signature is missing or does not match the decision.", 400)
    if not store.is_approver(user):
        raise Forbidden(f"{user} is not an active approver.", 403)
    req = store.get_request(request_id)
    if req is None:
        raise Forbidden("Unknown request.", 404)
    if user in {normalise_identity(req.get("requested_by")), normalise_identity(req.get("submitted_by"))}:
        raise Forbidden("The requester cannot decide their own request.", 403)
    if (draft_hash or "") != draft_sha256(req.get("draft_json")):
        raise Forbidden("Signature refused: the draft you were shown is not the stored draft.", 409)
    for _ in range(MAX_RETRIES):
        if store.has_decision(request_id):
            raise Forbidden("This request already has a decision. Decisions are never changed.", 409)
        seq0, prev = store.head()
        row = {"decision_id": str(uuid.uuid4()), "request_id": request_id, "decision": decision, "approver": user,
               "reason": reason.strip(), "decided_at": canon_ts(now or dt.datetime.now(dt.timezone.utc)),
               "meaning": meaning, "draft_sha256": draft_hash, "seq": seq0 + 1, "prev_hash": prev}
        row["row_hash"] = row_hash(prev, row)
        if store.insert_decision(row):
            return row
        # not ours: either someone decided this request first, or the chain head moved. Never report success.
    if store.has_decision(request_id):
        raise Forbidden("Another decision for this request was recorded first. Yours was not recorded.", 409)
    raise Forbidden("Decision was not recorded (rule check failed in the database).", 409)
