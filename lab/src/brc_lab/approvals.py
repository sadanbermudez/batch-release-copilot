"""File-backed approval records.

The agent path can only *create pending* requests (service.request_run_approval).
Approving is a separate human action (`python -m brc_lab.approve <request_id> --approver <id>`)
that writes an HMAC-signed record. run_plan accepts a request only if the record is signed,
approved by a named person other than the requester, matches the plan hash, is unexpired and unused.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path


class ApprovalError(Exception):
    pass


class ApprovalStore:
    def __init__(self, root: Path, ttl_s: float = 3600.0, clock=time.time):
        self.dir = Path(root) / "approvals"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ttl_s = ttl_s
        self.clock = clock
        self._key_path = Path(root) / "approval.key"

    # The signing key belongs to the approver tool. In production it lives in a vault the agent
    # identity cannot read; here it is a local file (see docs: known limit).
    def _key(self) -> bytes:
        env = os.environ.get("BRC_APPROVAL_KEY")
        if env:
            return env.encode()
        if not self._key_path.exists():
            self._key_path.write_text(secrets.token_hex(32))
        return self._key_path.read_text().strip().encode()

    @staticmethod
    def _msg(r: dict) -> bytes:
        return "|".join(str(r.get(k)) for k in ("request_id", "plan_id", "plan_hash", "status",
                                                 "approver_id", "decided_at")).encode()

    def _sign(self, r: dict) -> str:
        return hmac.new(self._key(), self._msg(r), hashlib.sha256).hexdigest()

    def _path(self, request_id: str) -> Path:
        if not request_id.replace("-", "").isalnum():
            raise ApprovalError("malformed request id")
        return self.dir / f"{request_id}.json"

    def _write(self, r: dict):
        p = self._path(r["request_id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(r, indent=1))
        os.replace(tmp, p)

    def load(self, request_id: str) -> dict:
        p = self._path(request_id)
        if not p.exists():
            raise ApprovalError(f"no approval record {request_id!r}")
        return json.loads(p.read_text())

    # --- agent side -----------------------------------------------------
    def create_pending(self, plan_id: str, plan_hash: str, requested_by: str, summary: str) -> dict:
        r = {"request_id": "req-" + secrets.token_hex(4), "plan_id": plan_id, "plan_hash": plan_hash,
             "requested_by": requested_by, "requested_at": self.clock(), "summary": summary,
             "status": "pending", "approver_id": None, "decided_at": None, "reason": None, "sig": None}
        self._write(r)
        return r

    def check_for_run(self, request_id: str, plan_id: str, plan_hash: str) -> dict:
        """Raise ApprovalError unless the record authorises exactly this plan, now."""
        r = self.load(request_id)
        if r["status"] == "consumed" or self._claim_path(request_id).exists():
            raise ApprovalError("approval already used (single-use)")
        if r["status"] != "approved":
            raise ApprovalError(f"request is {r['status']}, not approved")
        if not r.get("approver_id") or not str(r["approver_id"]).strip():
            raise ApprovalError("approval record has no approver id")
        if r["approver_id"] == r["requested_by"]:
            raise ApprovalError("approver must differ from requester")
        if not r.get("sig") or not hmac.compare_digest(r["sig"], self._sign(r)):
            raise ApprovalError("approval record signature invalid")
        if r["plan_id"] != plan_id or r["plan_hash"] != plan_hash:
            raise ApprovalError("approval was granted for a different plan")
        if self.clock() > r["decided_at"] + self.ttl_s:
            raise ApprovalError("approval expired")
        return r

    def claim(self, request_id: str):
        """Atomically take the single use of an approval (H3).

        O_CREAT|O_EXCL on a claim file is atomic on the local filesystem: of N concurrent callers
        (threads or processes) exactly one succeeds, the rest get ApprovalError. The claim is never
        released, so a fault during the run still burns the approval.
        """
        path = self._claim_path(request_id)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise ApprovalError("approval already used (single-use)") from None
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps({"request_id": request_id, "claimed_at": self.clock(), "pid": os.getpid()}))

    def _claim_path(self, request_id: str) -> Path:
        return self._path(request_id).with_suffix(".claimed")

    # --- human side -----------------------------------------------------
    def decide(self, request_id: str, approver_id: str, approve: bool, reason: str = "") -> dict:
        if not approver_id or not approver_id.strip():
            raise ApprovalError("approver id required")
        r = self.load(request_id)
        if r["status"] != "pending":
            raise ApprovalError(f"request is {r['status']}")
        r.update(status="approved" if approve else "rejected", approver_id=approver_id.strip(),
                 decided_at=self.clock(), reason=reason)
        r["sig"] = self._sign(r)
        self._write(r)
        return r
