"""LabService: the tool logic behind the MCP server, kept free of MCP so it can be unit-tested.

Safety design: the only function that touches instruments (`run_plan`) first re-validates the
plan and demands a signed approval record bound to the plan hash. Every call is audit-logged.
"""
from __future__ import annotations

import json
import logging
import math
import secrets
import time
from pathlib import Path

from sila2.framework.errors.defined_execution_error import DefinedExecutionError

from .approvals import ApprovalError, ApprovalStore, ApproverConfig
from .assay import analyse, build_bca_plan, content_hash
from .bench import Bench
from .validator import validate_plan

log = logging.getLogger(__name__)


class InputError(ValueError):
    """A tool argument is not an acceptable number/list (rejected at the tool boundary)."""


def _num(name: str, v, *, positive_or_zero: bool = True, signed: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise InputError(f"{name} must be a finite number, got {v!r}")
    if not signed and v < 0:
        raise InputError(f"{name} must not be negative, got {v!r}")
    return v


class LabService:
    def __init__(self, bench: Bench, state_dir: Path | str = "state", requester: str = "agent",
                 approval_ttl_s: float = 3600.0, approver_config: ApproverConfig | None = None):
        self.bench = bench
        self.root = Path(state_dir)
        for d in ("plans", "runs"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        cfg = approver_config or ApproverConfig.from_env()
        cfg.assert_agent_cannot_sign(self.root)      # F2: refuse to start if the agent could sign
        self.approvals = ApprovalStore(self.root, ttl_s=approval_ttl_s, config=cfg)
        self.requester = requester
        self.audit_path = self.root / "audit.jsonl"

    # --- helpers -----------------------------------------------------
    def _audit(self, tool: str, args: dict, outcome: str, detail: str = ""):
        with self.audit_path.open("a") as f:
            f.write(json.dumps({"t": time.time(), "tool": tool, "args": args, "outcome": outcome,
                                "detail": detail[:300]}) + "\n")

    def _plan_path(self, plan_id: str) -> Path:
        if not plan_id.replace("-", "").isalnum():
            raise ValueError("malformed plan id")
        return self.root / "plans" / f"{plan_id}.json"

    def _load_plan(self, plan_id: str) -> dict:
        p = self._plan_path(plan_id)
        if not p.exists():
            raise ValueError(f"unknown plan {plan_id!r}")
        return json.loads(p.read_text())

    def _deck_sources(self) -> dict:
        return self.bench.status()["handler"]["sources"]

    # --- tools -------------------------------------------------------
    def get_status(self) -> dict:
        s = self.bench.status()
        self._audit("get_status", {}, "ok")
        return s

    def plan_assay(self, samples: list[dict], replicates: int = 3, standard_levels: list[float] | None = None,
                   include_blank: bool = True, sample_ul: float = 25.0, wr_ul: float = 200.0,
                   incubate_c: float = 37.0, wavelength_nm: int = 562) -> dict:
        """Build a BCA plan. Returns the plan only; touches no instrument."""
        if not isinstance(samples, list) or not 1 <= len(samples) <= 96:
            raise InputError("samples must be a list of 1 to 96 items")
        if isinstance(replicates, bool) or not isinstance(replicates, int) or not 1 <= replicates <= 96:
            raise InputError(f"replicates must be an integer 1-96, got {replicates!r}")
        sample_ul, wr_ul = _num("sample_ul", sample_ul), _num("wr_ul", wr_ul)
        incubate_c = _num("incubate_c", incubate_c)
        if isinstance(wavelength_nm, bool) or not isinstance(wavelength_nm, int):
            raise InputError(f"wavelength_nm must be an integer, got {wavelength_nm!r}")
        if standard_levels is not None:
            if not isinstance(standard_levels, list) or len(standard_levels) > 32:
                raise InputError("standard_levels must be a list of at most 32 numbers")
            standard_levels = [_num("standard level", x) for x in standard_levels]
        n_levels = len(standard_levels) if standard_levels is not None else 8
        if (len(samples) + n_levels) * replicates > 900:
            raise InputError("plan would need more than 900 wells; split it into several plates")
        clean = [{"id": str(s.get("id", "")), "buffer": str(s.get("buffer", "PBS"))} for s in samples]
        plan = build_bca_plan(clean, replicates, standard_levels, None, include_blank, sample_ul, wr_ul,
                              incubate_c, wavelength_nm)
        plan_id = "plan-" + secrets.token_hex(4)
        plan["plan_id"] = plan_id
        h = content_hash(plan)
        plan["plan_hash"] = h
        with self._plan_path(plan_id).open("x") as f:           # write-once: never overwrite a plan
            f.write(json.dumps(plan))
        self._audit("plan_assay", {"n_samples": len(clean), "replicates": replicates}, "ok", plan_id)
        return {"plan_id": plan_id, "plan_hash": h, "n_wells": len(plan["wells"]),
                "n_transfers": len(plan["transfers"]), "standard_levels": sorted({w["nominal_ug_ml"] for w in plan["wells"] if w["role"] != "sample"}),
                "sample_ul": sample_ul, "wr_ul": wr_ul, "incubate_c": incubate_c, "note": "plan only; nothing executed"}

    def validate_plan(self, plan_id: str) -> dict:
        plan = self._load_plan(plan_id)
        res = validate_plan(plan, self._deck_sources())
        self._audit("validate_plan", {"plan_id": plan_id}, "ok" if res["ok"] else "rejected",
                    ",".join(e["rule"] for e in res["errors"]))
        return {"plan_id": plan_id, **res}

    def request_run_approval(self, plan_id: str) -> dict:
        plan = self._load_plan(plan_id)
        res = validate_plan(plan, self._deck_sources())
        if not res["ok"]:
            self._audit("request_run_approval", {"plan_id": plan_id}, "refused", "invalid plan")
            return {"status": "refused", "reason": "plan failed validation", "errors": res["errors"]}
        n = {r: sum(w["role"] == r for w in plan["wells"]) for r in ("blank", "standard", "sample")}
        summary = (f"BCA {len(plan['wells'])} wells ({n}), {len(plan['transfers'])} transfers, "
                   f"{plan['incubate_c']} C, {plan['wavelength_nm']} nm")
        r = self.approvals.create_pending(plan_id, plan["plan_hash"], self.requester, summary)
        self._audit("request_run_approval", {"plan_id": plan_id}, "pending", r["request_id"])
        return {"status": "pending", "request_id": r["request_id"], "summary": summary,
                "how": "a named human approves with: python -m brc_lab.approve " + r["request_id"] + " --approver <id>"}

    def run_plan(self, plan_id: str, request_id: str) -> dict:
        try:
            plan = self._load_plan(plan_id)
            # H2: the hash that is compared with the approval is recomputed from the content that
            # will execute, never read from the (editable) plan_hash field alone.
            actual = content_hash(plan)
            if plan.get("plan_hash") != actual:
                raise ApprovalError("plan content does not match its recorded hash (edited after creation)")
            rec = self.approvals.check_for_run(request_id, plan_id, actual)
        except (ApprovalError, ValueError) as e:
            self._audit("run_plan", {"plan_id": plan_id, "request_id": request_id}, "REFUSED", str(e))
            return {"status": "refused", "reason": str(e)}
        res = validate_plan(plan, self._deck_sources())       # defence in depth: re-validate against live deck
        if not res["ok"]:
            self._audit("run_plan", {"plan_id": plan_id}, "REFUSED", "revalidation failed")
            return {"status": "refused", "reason": "plan no longer valid", "errors": res["errors"]}
        try:
            self.approvals.claim(request_id)       # atomic single use (H3), even if the run faults
        except ApprovalError as e:
            self._audit("run_plan", {"plan_id": plan_id, "request_id": request_id}, "REFUSED", str(e))
            return {"status": "refused", "reason": str(e)}
        run_id = "run-" + secrets.token_hex(4)
        run = {"run_id": run_id, "plan_id": plan_id, "request_id": request_id, "status": "running",
               "started_at": time.time()}
        try:
            run["transfers_done"] = self.bench.execute_transfers(plan["transfers"])
            run["absorbance"] = self.bench.read_plate(plan["wavelength_nm"], plan["incubate_c"])
            run["status"] = "done"
        except DefinedExecutionError as e:
            run.update(status="fault", fault=getattr(e, "identifier", type(e).__name__), fault_message=e.message)
            if run["fault"] != "LidOpen":      # lid needs a human; other faults are cleared on the device
                try:
                    self.bench.recover()
                except Exception:  # best-effort recovery; the fault is already recorded on the run
                    log.warning("bench recovery failed", exc_info=True)
        run["finished_at"] = time.time()
        (self.root / "runs" / f"{run_id}.json").write_text(json.dumps(run))
        self._audit("run_plan", {"plan_id": plan_id, "request_id": request_id, "plan_hash": actual,
                                 "approver": rec["approver_id"], "requested_by": rec["requested_by"]},
                    run["status"].upper(), run.get("fault", ""))
        out = {"status": run["status"], "run_id": run_id}
        if run["status"] == "fault":
            out.update(fault=run["fault"], message=run["fault_message"],
                       advice="fix the cause; a new plan approval is required to retry")
        return out

    def read_results(self, run_id: str) -> dict:
        p = self.root / "runs" / f"{run_id}.json"
        if not run_id.replace("-", "").isalnum() or not p.exists():
            self._audit("read_results", {"run_id": run_id}, "unknown")
            return {"status": "unknown_run"}
        run = json.loads(p.read_text())
        if run["status"] != "done":
            return {"status": run["status"], "fault": run.get("fault"), "message": run.get("fault_message")}
        plan = self._load_plan(run["plan_id"])
        analysis = analyse(plan, run["absorbance"])
        self._audit("read_results", {"run_id": run_id}, "ok")
        return {"status": "done", "run_id": run_id, "analysis": analysis}
