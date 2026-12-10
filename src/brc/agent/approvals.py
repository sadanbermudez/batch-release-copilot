"""Approval rules, enforced on the server side of the App. The agent never imports this module.

What a decision row is: the acceptance of an AI DRAFT by a named, authorised reviewer, with the meaning of the
decision, a reason, the SHA-256 of the exact draft shown, a UTC time and a link to the previous decision (hash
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
# Decision rows written before the hash chain existed (no seq), reviewed 2026-12-09: id -> latest allowed decided_at
# (the chain went live that evening, so a genuine legacy row is older than this bound). The exemption holds only for
# ONE row with that id, older than the bound; a reused id or a newer time is reported (re-audit 2b H1). Any other row
# without a sequence number is a problem. This list only ever grows through a reviewed change.
KNOWN_UNCHAINED = {"297664d4-1763-472a-a6a3-70b5fedbc850": "2026-12-10T00:00:00.000000Z"}
MEANINGS = {
    "APPROVED": "Reviewed and approved for submission to QMS",
    "REJECTED": "Reviewed and rejected: not for submission to QMS",
}
MAX_RETRIES = 3
VOID = "VOID"
APP_WRITER = "service:brc-app"  # the App wrote the row; requested_by is the signed-in person
VOID_APPROVER = "system:void-legacy"
VOID_MEANING = "Voided by the system: the request has no human requester, so it can never be decided"
VOID_REASON = "pre-fix request, no human requester"
LEGACY_NOTE = "legacy: no human requester, cannot be decided"
# Same rule as identity.is_human_identity, as a Spark RLIKE pattern (no backslashes, so no quoting problems).
SQL_HUMAN = ("lower(trim(coalesce({c}, ''))) RLIKE '^[^@ ]+@[^@ ]+[.][^@ ]+$' "
             "AND NOT startswith(lower(trim(coalesce({c}, ''))), 'service:')")


def has_human_requester(req: dict | None) -> bool:
    """True when the request was made by a real signed-in person (not empty, not a service identity)."""
    return req is not None and is_human_identity(normalise_identity(req.get("requested_by")))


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


def now_ms() -> dt.datetime:
    """Current UTC time cut to whole milliseconds: the SQL API hands timestamps back with millisecond text, so a
    hash over microseconds could not be recomputed from what the table returns (found in the F5 live run)."""
    n = dt.datetime.now(dt.timezone.utc)
    return n.replace(microsecond=n.microsecond // 1000 * 1000)


def row_hash(prev_hash: str, row: dict) -> str:
    """Hash over every field that matters, in a fixed order, JSON-encoded so no field can run into the next."""
    payload = [prev_hash, int(row["seq"]), row["decision_id"], row["request_id"], row["decision"], row["approver"],
               row["reason"], row["meaning"], row["draft_sha256"], canon_ts(row["decided_at"])]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _hash_matches_finer_time(r: dict) -> bool:
    """Rows written before now_ms() existed were hashed over microsecond text, but the table returns milliseconds.
    Accept such a row only if the hash matches some microsecond refinement of the stored millisecond time."""
    try:
        base = canon_ts(r["decided_at"])[:-4]  # 'YYYY-MM-DDTHH:MM:SS.mmm'
        return any(row_hash(r.get("prev_hash") or "", dict(r, decided_at=f"{base}{u:03d}Z")) == r.get("row_hash")
                   for u in range(1000))
    except (KeyError, ValueError):
        return False


def is_known_legacy(r: dict, id_count: dict | None = None) -> bool:
    """A reviewed pre-chain row: listed id, the only row with that id, decided before the listed bound."""
    bound = KNOWN_UNCHAINED.get(str(r.get("decision_id")))
    if bound is None or r.get("seq") not in (None, ""):
        return False
    if id_count is not None and id_count.get(r.get("decision_id"), 0) != 1:
        return False
    try:
        return canon_ts(r.get("decided_at")) < bound
    except ValueError:
        return False


def sql_counted_decision(alias: str = "d") -> str:
    """SQL condition for a decision row that may count as a request's status: chained, or a reviewed legacy row
    older than its bound. Used by approval_status_v so an unchained forged row never shows as APPROVED."""
    legacy = " OR ".join(f"({alias}.decision_id = '{i}' AND {alias}.decided_at < TIMESTAMP '{b[:19]}Z')"
                         for i, b in sorted(KNOWN_UNCHAINED.items()))
    return f"({alias}.seq IS NOT NULL" + (f" OR {legacy})" if legacy else ")")


def verify_chain(rows: list[dict]) -> list[str]:
    """Check the decision hash chain. Returns a list of problems; an empty list means the chain is intact.

    Rows are those with a seq (decisions written after the chain was introduced). Detects an edited field, a
    deleted row, a reordered row, a forked chain (two rows with the same seq) and an inserted row.
    A full recompute of every hash by the table owner is NOT detectable from the table alone: keep an external
    anchor (publish the head hash periodically, scripts/print_chain_head.py). Cannot detect deletion of the newest rows (a truncated tail) unless the latest hash was recorded elsewhere:
    publish the head hash (see scripts/verify_decision_chain.py --print-head) to an independent place.
    """
    problems: list[str] = []
    unchained = [r for r in rows if r.get("seq") in (None, "")]
    id_count: dict = {}
    for r in rows:
        id_count[r.get("decision_id")] = id_count.get(r.get("decision_id"), 0) + 1
    for r in unchained:
        if is_known_legacy(r, id_count):
            continue
        problems.append(f"decision {r.get('decision_id')}: no sequence number (row outside the chain)")
    for did, n in id_count.items():
        if n > 1:
            problems.append(f"decision id {did}: used by {n} rows")
    bad_seq = []
    for r in rows:
        if r not in unchained:
            try:
                int(r["seq"])
            except (TypeError, ValueError):
                bad_seq.append(r)
                problems.append(f"decision {r.get('decision_id')}: sequence number {r.get('seq')!r} is not an integer")
    unchained = unchained + bad_seq
    per_request: dict = {}
    for r in rows:  # chained and unchained: a second decision outside the chain still counts
        per_request.setdefault(r.get("request_id"), []).append(r.get("seq"))
    for rid, seqs in per_request.items():
        if len(seqs) > 1:
            problems.append(f"request {rid}: {len(seqs)} decisions (seq {seqs}); one decision per request")
    rows = sorted((r for r in rows if r not in unchained), key=lambda r: int(r["seq"]))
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
        if want is not None and want != r.get("row_hash") and not _hash_matches_finer_time(r):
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
        return list(self.decisions)  # all rows, so verify_chain sees rows outside the chain too

    def request_for_hash(self, h):
        return next((r for r in self.requests.values() if draft_sha256(r.get("draft_json")) == h), None)

    def insert_request(self, row) -> bool:
        if self.request_for_hash(draft_sha256(row["draft_json"])) is not None or row["request_id"] in self.requests:
            return False
        self.requests[row["request_id"]] = dict(row)
        return True

    def insert_decision(self, row) -> bool:
        """True only if THIS decision (by decision_id) was written."""
        if self.has_decision(row["request_id"]) or self.head() != (row["seq"] - 1, row["prev_hash"]):
            return False
        req = self.requests.get(row["request_id"])
        if req is not None and (row["decision"] == VOID) == has_human_requester(req):
            return False  # human requests are never voided; requests without a human are only ever voided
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
        rows = self.sql(f"SELECT {cols} FROM {self.fq}.approval_decisions ORDER BY seq")
        return [dict(r, seq=int(r["seq"])) if r.get("seq") not in (None, "") else dict(r, seq=None) for r in rows]

    def request_for_hash(self, h):
        r = self.sql(f"SELECT request_id FROM {self.fq}.approval_requests WHERE sha2(draft_json, 256) = :h LIMIT 1",
                     {"h": h})
        return r[0] if r else None

    def insert_request(self, row) -> bool:
        """One request per draft hash, enforced in the INSERT itself."""
        self.sql(
            f"INSERT INTO {self.fq}.approval_requests (request_id, batch_id, draft_json, requested_by, submitted_by, "
            "submitted_at) SELECT :r, :b, :d, :q, :s, current_timestamp() "
            f"WHERE NOT EXISTS (SELECT 1 FROM {self.fq}.approval_requests x WHERE sha2(x.draft_json, 256) = :h "
            "OR x.request_id = :r)",
            {"r": row["request_id"], "b": row["batch_id"], "d": row["draft_json"], "q": row["requested_by"],
             "s": row["submitted_by"], "h": draft_sha256(row["draft_json"])})
        return bool(self.sql(f"SELECT 1 AS x FROM {self.fq}.approval_requests WHERE request_id = :r",
                             {"r": row["request_id"]}))

    def insert_decision(self, row) -> bool:
        """Insert, then confirm that THIS decision_id exists. Another approver's row never counts as ours.
        A VOID row is the one exception to the approver rule: it is written by the system, and only for a request
        that has no human requester. A normal decision is only written for a request that has one."""
        is_void = row["decision"] == VOID
        self.sql(
            f"INSERT INTO {self.fq}.approval_decisions ({', '.join(self.COLS)}) "
            "SELECT :id, r.request_id, :d, :u, :why, CAST(:t AS TIMESTAMP), :m, :h, CAST(:seq AS BIGINT), :prev, :rh "
            f"FROM {self.fq}.approval_requests r WHERE r.request_id = :r "
            "AND lower(trim(coalesce(r.requested_by, ''))) <> :u AND lower(trim(coalesce(r.submitted_by, ''))) <> :u "
            "AND sha2(r.draft_json, 256) = :h "
            + (f"AND NOT ({SQL_HUMAN.format(c='r.requested_by')}) " if is_void else
               f"AND {SQL_HUMAN.format(c='r.requested_by')} "
               f"AND EXISTS (SELECT 1 FROM {self.fq}.approvers a WHERE lower(trim(a.email)) = :u "
               "AND a.valid_from <= current_timestamp() AND (a.valid_to IS NULL OR a.valid_to > current_timestamp())) ") +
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
    """Record one approve or reject decision as a recorded acceptance step (not an electronic signature). Raises Forbidden if any rule fails.

    meaning:          the meaning of the decision shown to the user; must be the fixed text for this decision.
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
        raise Forbidden("Decision refused: the re-entered identity does not match the signed-in user.", 403)
    if (meaning or "") != MEANINGS[decision]:
        raise Forbidden("Decision refused: the meaning of the decision is missing or does not match the decision.", 400)
    if not store.is_approver(user):
        raise Forbidden(f"{user} is not an active approver.", 403)
    req = store.get_request(request_id)
    if req is None:
        raise Forbidden("Unknown request.", 404)
    if not has_human_requester(req):
        raise Forbidden(LEGACY_NOTE, 403)
    if user in {normalise_identity(req.get("requested_by")), normalise_identity(req.get("submitted_by"))}:
        raise Forbidden("The requester cannot decide their own request.", 403)
    if (draft_hash or "") != draft_sha256(req.get("draft_json")):
        raise Forbidden("Decision refused: the draft you were shown is not the stored draft.", 409)
    for _ in range(MAX_RETRIES):
        if store.has_decision(request_id):
            raise Forbidden("This request already has a decision. Decisions are never changed.", 409)
        seq0, prev = store.head()
        row = {"decision_id": str(uuid.uuid4()), "request_id": request_id, "decision": decision, "approver": user,
               "reason": reason.strip(), "decided_at": canon_ts(now or now_ms()),
               "meaning": meaning, "draft_sha256": draft_hash, "seq": seq0 + 1, "prev_hash": prev}
        row["row_hash"] = row_hash(prev, row)
        if store.insert_decision(row):
            return row
        # not ours: either someone decided this request first, or the chain head moved. Never report success.
    if store.has_decision(request_id):
        raise Forbidden("Another decision for this request was recorded first. Yours was not recorded.", 409)
    raise Forbidden("Decision was not recorded (rule check failed in the database).", 409)


def void_request(store, request_id: str, *, now: dt.datetime | None = None) -> dict:
    """Append a VOID decision (system identity, chained) to a request that has no human requester.

    Nothing is updated or deleted. The view then shows the request as VOID, so it leaves the pending queue.
    Refused for a request that has a human requester or already has a decision."""
    req = store.get_request(request_id)
    if req is None:
        raise Forbidden("Unknown request.", 404)
    if has_human_requester(req):
        raise Forbidden("Only a request with no human requester can be voided.", 403)
    for _ in range(MAX_RETRIES):
        if store.has_decision(request_id):
            raise Forbidden("This request already has a decision.", 409)
        seq0, prev = store.head()
        row = {"decision_id": str(uuid.uuid4()), "request_id": request_id, "decision": VOID, "approver": VOID_APPROVER,
               "reason": VOID_REASON, "decided_at": canon_ts(now or now_ms()),
               "meaning": VOID_MEANING, "draft_sha256": draft_sha256(req.get("draft_json")), "seq": seq0 + 1,
               "prev_hash": prev}
        row["row_hash"] = row_hash(prev, row)
        if store.insert_decision(row):
            return row
    raise Forbidden("Void was not recorded (rule check failed in the database).", 409)


def request_approval(store, who: str, batch_id: str, draft_json: str, *, now=None) -> str:
    """The signed-in human starts the approval request for the draft they were shown. One request per draft hash."""
    who = normalise_identity(who)
    if not is_human_identity(who):
        raise Forbidden("Only a signed-in person can request approval.", 401)
    if not (draft_json or "").strip() or not (batch_id or "").strip():
        raise Forbidden("There is no draft to request approval for.", 400)
    if store.request_for_hash(draft_sha256(draft_json)) is not None:
        raise Forbidden("This draft was already submitted for approval.", 409)
    rid = str(uuid.uuid4())
    if not store.insert_request({"request_id": rid, "batch_id": batch_id, "draft_json": draft_json,
                                 "requested_by": who, "submitted_by": APP_WRITER}):
        raise Forbidden("This draft was already submitted for approval.", 409)
    return rid
