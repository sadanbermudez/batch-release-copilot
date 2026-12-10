"""File-backed approval records.

The agent path can only *create pending* requests (service.request_run_approval).
Approving is a separate human action (`python -m brc_lab.approve <request_id> --approver <id>`)
that writes an Ed25519-signed record. run_plan accepts a request only if the record is signed,
approved by an allow-listed person with the approver role who is not the requester or the agent,
matches the plan hash, is unexpired and unused.

Key separation (F2): the signing key is a PRIVATE key held by the approver process in a path the
agent cannot read. The agent side only holds the PUBLIC key (verify-only), so it cannot mint
approvals even if it is compromised. `LabService` refuses to start if it can read a private key
path (BRC_APPROVER_KEY_FILE or any path in ApproverConfig.forbidden_key_paths). Residual limit:
if agent and approver run as the same OS user on the same host, file permissions alone do not
stop a hostile agent from reading the key; use a separate OS account or machine.
"""
from __future__ import annotations

import json
import os
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

APPROVER_ROLE = "qa_approver"
DEFAULT_AGENT_IDS = ("agent", "service:lab-agent")


class ApprovalError(Exception):
    pass


class SecurityConfigError(Exception):
    """The agent process is configured in a way that breaks the approval trust boundary."""


def normalize_id(s: str) -> str:
    """Canonical identity: NFKC, drop invisible/format characters, strip, casefold (H4)."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cf", "Cc"))
    return s.strip().casefold()


def can_read(path: str | os.PathLike) -> bool:
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def generate_keypair(private_path: Path, public_path: Path) -> None:
    """Create an Ed25519 keypair. Private key: approver side only. Public key: given to the agent."""
    key = Ed25519PrivateKey.generate()
    private_path, public_path = Path(private_path), Path(public_path)
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(private_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    public_path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                          serialization.PublicFormat.SubjectPublicKeyInfo))


def make_dev_zone(base: Path, approvers: list[dict]) -> tuple[ApproverConfig, Path]:
    """Dev/test/eval helper: key in base/vault, public key + allow-list in base/trust."""
    base = Path(base)
    key, pub, lst = base / "vault" / "approver.key", base / "trust" / "approver.pub", base / "trust" / "approvers.json"
    generate_keypair(key, pub)
    lst.write_text(json.dumps({"approvers": approvers}))
    return ApproverConfig(pub, lst), key


@dataclass
class ApproverConfig:
    """Where the agent finds what it may read: public key and approver allow-list (read-only)."""
    public_key_file: Path | None = None
    approvers_file: Path | None = None            # {"approvers": [{"id": "...", "roles": ["qa_approver"]}]}
    agent_ids: tuple[str, ...] = DEFAULT_AGENT_IDS
    forbidden_key_paths: list[Path] = field(default_factory=list)   # private key must not be readable

    @classmethod
    def from_env(cls) -> ApproverConfig:
        e = os.environ.get
        forb = [Path(e("BRC_APPROVER_KEY_FILE"))] if e("BRC_APPROVER_KEY_FILE") else []
        return cls(Path(e("BRC_APPROVER_PUBKEY_FILE")) if e("BRC_APPROVER_PUBKEY_FILE") else None,
                   Path(e("BRC_APPROVERS_FILE")) if e("BRC_APPROVERS_FILE") else None,
                   forbidden_key_paths=forb)

    def assert_agent_cannot_sign(self, state_root: Path) -> None:
        """Agent start-up guard: refuse to run if a private approver key is readable."""
        legacy = [Path(state_root) / "approval.key", Path(state_root) / "approver.key"]
        for p in [*self.forbidden_key_paths, *legacy]:
            if p.exists() and can_read(p):
                raise SecurityConfigError(
                    f"agent process can read the approver key {p}; move it outside the agent's "
                    "readable paths (see docs/b5-lab-agent.md, 'Approval key')")


class ApprovalStore:
    def __init__(self, root: Path, ttl_s: float = 3600.0, clock=time.time,
                 config: ApproverConfig | None = None, signing_key_file: Path | None = None):
        self.dir = Path(root) / "approvals"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ttl_s = ttl_s
        self.clock = clock
        self.config = config or ApproverConfig.from_env()
        self.signing_key_file = Path(signing_key_file) if signing_key_file else (
            Path(os.environ["BRC_APPROVER_KEY_FILE"]) if os.environ.get("BRC_APPROVER_KEY_FILE") else None)

    # --- keys and allow-list -----------------------------------------
    def _public_key(self) -> Ed25519PublicKey:
        pf = self.config.public_key_file
        if not pf or not Path(pf).exists():
            raise ApprovalError("approver public key not configured (BRC_APPROVER_PUBKEY_FILE)")
        k = serialization.load_pem_public_key(Path(pf).read_bytes())
        if not isinstance(k, Ed25519PublicKey):
            raise ApprovalError("approver public key is not Ed25519")
        return k

    def _allowlist(self) -> dict[str, set[str]]:
        af = self.config.approvers_file
        if not af or not Path(af).exists():
            raise ApprovalError("approver allow-list not configured (BRC_APPROVERS_FILE)")
        data = json.loads(Path(af).read_text())
        return {normalize_id(a["id"]): set(a.get("roles", [])) for a in data.get("approvers", [])}

    def _agent_ids(self) -> set[str]:
        return {normalize_id(a) for a in self.config.agent_ids}

    def _check_approver(self, approver_id: str, requested_by: str) -> str:
        """Return the canonical approver id or raise (H4)."""
        a = normalize_id(approver_id)
        if not a:
            raise ApprovalError("approver id required")
        if a in self._agent_ids():
            raise ApprovalError("the agent identity can never approve")
        if a == normalize_id(requested_by):
            raise ApprovalError("approver must differ from requester")
        roles = self._allowlist().get(a)
        if roles is None:
            raise ApprovalError(f"approver {a!r} is not on the approver allow-list")
        if APPROVER_ROLE not in roles:
            raise ApprovalError(f"approver {a!r} does not have the {APPROVER_ROLE} role")
        return a

    @staticmethod
    def _msg(r: dict) -> bytes:
        keys = ("request_id", "plan_id", "plan_hash", "status", "approver_id", "decided_at",
                "requested_by", "requested_at", "summary", "reason")
        return json.dumps([r.get(k) for k in keys], ensure_ascii=True).encode()

    def _sign(self, r: dict) -> str:
        if not self.signing_key_file:
            raise ApprovalError("no approver signing key configured on this process (approver side only)")
        key = serialization.load_pem_private_key(Path(self.signing_key_file).read_bytes(), password=None)
        return key.sign(self._msg(r)).hex()

    def _verify(self, r: dict) -> bool:
        try:
            self._public_key().verify(bytes.fromhex(r.get("sig") or ""), self._msg(r))
            return True
        except (InvalidSignature, ValueError):
            return False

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
        if not r.get("sig") or not self._verify(r):
            raise ApprovalError("approval record signature invalid")
        if not r.get("approver_id") or not str(r["approver_id"]).strip():
            raise ApprovalError("approval record has no approver id")
        self._check_approver(r["approver_id"], r["requested_by"])      # also re-checks revocation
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
        # Second marker in the record itself, so deleting the claim file does not re-enable it (re-audit N4).
        if self._path(request_id).exists():
            r = self.load(request_id)
            r.update(status="consumed", consumed_at=self.clock())
            self._write(r)

    def _claim_path(self, request_id: str) -> Path:
        return self._path(request_id).with_suffix(".claimed")

    # --- human side -----------------------------------------------------
    def decide(self, request_id: str, approver_id: str, approve: bool, reason: str = "") -> dict:
        r = self.load(request_id)
        if r["status"] != "pending":
            raise ApprovalError(f"request is {r['status']}")
        approver = self._check_approver(approver_id, r["requested_by"])
        r.update(status="approved" if approve else "rejected", approver_id=approver,
                 decided_at=self.clock(), reason=reason)
        r["sig"] = self._sign(r)
        self._write(r)
        return r
