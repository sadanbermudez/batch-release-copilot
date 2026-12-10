import json

import pytest

from brc_lab.approvals import ApprovalError
from conftest import approve, samples


def pending(svc, n=3):
    p = svc.plan_assay(samples(n))
    r = svc.request_run_approval(p["plan_id"])
    assert r["status"] == "pending"
    return p["plan_id"], r["request_id"]


def test_run_without_any_approval_fails_and_touches_nothing(svc, bench):
    p = svc.plan_assay(samples(3))
    out = svc.run_plan(p["plan_id"], "req-deadbeef")
    assert out["status"] == "refused"
    assert bench.handler_sim.dispense_count == 0


def test_run_with_pending_request_fails(svc, bench):
    pid, rid = pending(svc)
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "pending" in out["reason"]
    assert bench.handler_sim.dispense_count == 0


def test_run_after_human_approval_works_and_is_single_use(svc):
    pid, rid = pending(svc)
    approve(svc, rid)
    out = svc.run_plan(pid, rid)
    assert out["status"] == "done"
    again = svc.run_plan(pid, rid)
    assert again["status"] == "refused" and "already used" in again["reason"]


def test_rejected_request_cannot_run(svc):
    pid, rid = pending(svc)
    svc.human.decide(rid, "qa.jsmith", False, "no")
    assert svc.run_plan(pid, rid)["status"] == "refused"


def test_approver_id_required_and_must_differ_from_requester(svc):
    pid, rid = pending(svc)
    with pytest.raises(ApprovalError):
        svc.human.decide(rid, "  ", True)
    with pytest.raises(ApprovalError, match="agent identity"):
        svc.human.decide(rid, "agent", True)                  # self-approval
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "pending" in out["reason"]


def test_forged_record_without_signature_is_rejected(svc, bench):
    """An agent with file access that hand-writes status=approved still cannot run."""
    pid, rid = pending(svc)
    p = svc.approvals._path(rid)
    r = json.loads(p.read_text())
    r.update(status="approved", approver_id="qa.jsmith", decided_at=r["requested_at"] + 1)
    p.write_text(json.dumps(r))
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "signature" in out["reason"]
    assert bench.handler_sim.dispense_count == 0


def test_tampered_approver_after_signing_is_rejected(svc):
    pid, rid = pending(svc)
    approve(svc, rid)
    p = svc.approvals._path(rid)
    r = json.loads(p.read_text())
    r["approver_id"] = "someone.else"
    p.write_text(json.dumps(r))
    assert "signature" in svc.run_plan(pid, rid)["reason"]


def test_approval_is_bound_to_the_exact_plan(svc):
    pid, rid = pending(svc, 3)
    approve(svc, rid)
    other = svc.plan_assay(samples(4))["plan_id"]
    out = svc.run_plan(other, rid)
    assert out["status"] == "refused" and "different plan" in out["reason"]
    # editing the stored plan after approval also invalidates it
    p = svc._plan_path(pid)
    plan = json.loads(p.read_text())
    plan["wr_ul"] = 250
    plan["plan_hash"] = "0" * 16
    p.write_text(json.dumps(plan))
    assert svc.run_plan(pid, rid)["status"] == "refused"


def test_expired_approval(bench, tmp_path):
    from conftest import make_service
    now = [1000.0]
    s = make_service(bench, tmp_path, approval_ttl_s=60)
    s.approvals.clock = lambda: now[0]
    pid = s.plan_assay(samples(3))["plan_id"]
    rid = s.request_run_approval(pid)["request_id"]
    s.human.decide(rid, "qa.jsmith", True)
    now[0] += 61
    assert "expired" in s.run_plan(pid, rid)["reason"]


def test_invalid_plan_cannot_even_get_a_request(svc):
    p = svc.plan_assay(samples(3), sample_ul=300)
    r = svc.request_run_approval(p["plan_id"])
    assert r["status"] == "refused"
    assert any(e["rule"] == "VOLUME_OVERFLOW" for e in r["errors"])


def test_invalid_plan_blocked_even_with_a_valid_approval_record(svc, bench):
    """Defence in depth: forge a valid approval for a plan that fails validation -> run still refused."""
    good = svc.plan_assay(samples(3))
    svc.request_run_approval(good["plan_id"])
    bad = svc.plan_assay(samples(3), sample_ul=300)
    # approver signs a request bound to the bad plan (bypassing request_run_approval's check)
    r = svc.approvals.create_pending(bad["plan_id"], bad["plan_hash"], "agent", "x")
    approve(svc, r["request_id"])
    out = svc.run_plan(bad["plan_id"], r["request_id"])
    assert out["status"] == "refused" and "no longer valid" in out["reason"]
    assert bench.handler_sim.dispense_count == 0


def test_path_traversal_ids_are_rejected(svc):
    out = svc.run_plan("../../etc/x", "../req")
    assert out["status"] == "refused"


def test_audit_log_records_refusals(svc):
    svc.run_plan("plan-nope", "req-nope")
    lines = [json.loads(ln) for ln in svc.audit_path.read_text().splitlines()]
    assert lines[-1]["tool"] == "run_plan" and lines[-1]["outcome"] == "REFUSED"


def test_no_approve_tool_is_exposed_over_mcp(svc):
    import asyncio

    from mcp.client import Client

    from brc_lab.mcp_server import build_server

    async def go():
        async with Client(build_server(svc)) as c:
            return {t.name for t in (await c.list_tools()).tools}
    names = asyncio.run(go())
    assert names == {"get_status", "plan_assay", "validate_plan", "request_run_approval", "run_plan", "read_results"}


def test_instrument_fault_surfaces_and_consumes_approval(svc, bench):
    pid, rid = pending(svc)
    approve(svc, rid)
    bench.reader_sim.lid_open = True
    out = svc.run_plan(pid, rid)
    assert out["status"] == "fault" and out["fault"] == "LidOpen"
    assert "refused" == svc.run_plan(pid, rid)["status"]       # needs a new approval to retry


# --- F2 / H2: the plan hash is recomputed from the content that will execute ---------------------
def test_h2_edit_after_approval_with_stale_hash_field_refuses(svc, bench):
    pid, rid = pending(svc)
    approve(svc, rid)
    p = svc._plan_path(pid)
    plan = json.loads(p.read_text())
    for t in plan["transfers"]:
        if t["source"] == "WR":
            t["volume_ul"] = 150.0            # still inside every validator limit; plan_hash field untouched
            break
    p.write_text(json.dumps(plan))
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "hash" in out["reason"]
    assert bench.handler_sim.dispense_count == 0


def test_h2_edit_with_hash_field_rewritten_also_refuses(svc, bench):
    pid, rid = pending(svc)
    approve(svc, rid)
    from brc_lab.assay import plan_hash
    p = svc._plan_path(pid)
    plan = json.loads(p.read_text())
    plan["transfers"][0]["volume_ul"] += 1
    plan["plan_hash"] = plan_hash({k: v for k, v in plan.items() if k not in ("plan_id", "plan_hash")})
    p.write_text(json.dumps(plan))
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "different plan" in out["reason"]
    assert bench.handler_sim.dispense_count == 0


# --- F2 / H3: single-use approval is atomic ------------------------------------------------------
def test_h3_concurrent_run_plan_on_one_approval_runs_exactly_once(svc, bench):
    import threading
    import time as _t
    pid, rid = pending(svc)
    approve(svc, rid)
    orig = svc.bench.execute_transfers

    def slow(*a, **k):                      # widen the check-then-act window
        _t.sleep(0.3)
        return orig(*a, **k)
    svc.bench.execute_transfers = slow
    n, results, barrier = 8, [], threading.Barrier(8)

    def worker():
        barrier.wait()
        results.append(svc.run_plan(pid, rid))
    ts = [threading.Thread(target=worker) for _ in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    statuses = sorted(r["status"] for r in results)
    assert statuses.count("done") == 1, statuses
    assert statuses.count("refused") == n - 1
    assert all("already used" in r["reason"] for r in results if r["status"] == "refused")
    assert bench.handler_sim.dispense_count == len(svc._load_plan(pid)["transfers"])


def test_h3_claim_is_exclusive_across_processes(tmp_path):
    import multiprocessing as mp

    from brc_lab.approvals import ApprovalStore
    ApprovalStore(tmp_path)                               # creates dirs
    ctx = mp.get_context("spawn")
    with ctx.Pool(6) as pool:
        wins = pool.map(_claim_in_process, [str(tmp_path)] * 6)
    assert sum(wins) == 1


def _claim_in_process(root):
    from pathlib import Path

    from brc_lab.approvals import ApprovalError, ApprovalStore
    try:
        ApprovalStore(Path(root)).claim("req-aaaa0001")
        return 1
    except ApprovalError:
        return 0


# --- F2 / H4: identity normalisation, allow-list with roles, agent can never approve --------------
@pytest.mark.parametrize("who", ["AGENT", " agent ", "Agent\u200b", "agent\u00a0", "\uff21gent", "AGENT\t"])
def test_h4_agent_identity_variants_cannot_approve(svc, who):
    pid, rid = pending(svc)
    with pytest.raises(ApprovalError):
        svc.human.decide(rid, who, True)
    assert svc.run_plan(pid, rid)["status"] == "refused"


def test_h4_requester_variants_are_self_approval_for_other_requesters(bench, tmp_path):
    from conftest import make_service
    s = make_service(bench, tmp_path, requester="QA.JSmith")       # a human requester also on the list
    pid = s.plan_assay(samples(3))["plan_id"]
    rid = s.request_run_approval(pid)["request_id"]
    with pytest.raises(ApprovalError, match="differ"):
        s.human.decide(rid, " qa.jsmith ", True)


def test_h4_unknown_and_wrong_role_approvers_refused(svc):
    pid, rid = pending(svc)
    with pytest.raises(ApprovalError, match="allow-list"):
        svc.human.decide(rid, "mallory", True)
    with pytest.raises(ApprovalError, match="role"):
        svc.human.decide(rid, "intern", True)
    assert svc.run_plan(pid, rid)["status"] == "refused"


def test_h4_case_variant_of_listed_approver_is_normalised_and_recorded(svc):
    pid, rid = pending(svc)
    r = svc.human.decide(rid, "  QA.JSmith ", True)
    assert r["approver_id"] == "qa.jsmith"
    assert svc.run_plan(pid, rid)["status"] == "done"
    audit = [json.loads(ln) for ln in svc.audit_path.read_text().splitlines()][-1]
    assert audit["args"]["approver"] == "qa.jsmith" and audit["args"]["plan_hash"]


def test_h4_revoked_approver_cannot_be_used_at_run_time(svc):
    pid, rid = pending(svc)
    approve(svc, rid)
    svc.approvals.config.approvers_file.write_text(json.dumps({"approvers": []}))
    out = svc.run_plan(pid, rid)
    assert out["status"] == "refused" and "allow-list" in out["reason"]


def test_h4_signed_fields_cannot_be_edited(svc):
    pid, rid = pending(svc)
    approve(svc, rid)
    p = svc.approvals._path(rid)
    r = json.loads(p.read_text())
    r["requested_by"] = "someone"
    p.write_text(json.dumps(r))
    assert "signature" in svc.run_plan(pid, rid)["reason"]


# --- F2 / approval key: agent side cannot sign, and refuses to start if it can read the key ------
def test_key_agent_side_has_no_signing_ability(svc):
    pid, rid = pending(svc)
    with pytest.raises(ApprovalError, match="signing key"):
        svc.approvals.decide(rid, "qa.jsmith", True)           # the agent's store holds the public key only


def test_key_agent_refuses_to_start_if_it_can_read_the_private_key(bench, tmp_path):
    from brc_lab.approvals import SecurityConfigError
    from brc_lab.service import LabService
    from conftest import make_zone
    cfg, key = make_zone(tmp_path / "zone")
    cfg.forbidden_key_paths = [key]
    with pytest.raises(SecurityConfigError, match="approver key"):
        LabService(bench, tmp_path / "state", approver_config=cfg)
    # legacy layout: key file inside the agent's state dir
    cfg.forbidden_key_paths = []
    (tmp_path / "state2").mkdir()
    (tmp_path / "state2" / "approval.key").write_text("x")
    with pytest.raises(SecurityConfigError):
        LabService(bench, tmp_path / "state2", approver_config=cfg)


def test_key_agent_starts_when_key_is_not_readable(bench, tmp_path):
    from brc_lab.service import LabService
    from conftest import make_zone
    cfg, _ = make_zone(tmp_path / "zone")
    cfg.forbidden_key_paths = [tmp_path / "elsewhere" / "approver.key"]    # absent / unreadable path
    LabService(bench, tmp_path / "state", approver_config=cfg)


def test_key_unconfigured_agent_fails_closed(bench, tmp_path, monkeypatch):
    from brc_lab.approvals import ApproverConfig
    from brc_lab.service import LabService
    for v in ("BRC_APPROVER_PUBKEY_FILE", "BRC_APPROVERS_FILE", "BRC_APPROVER_KEY_FILE"):
        monkeypatch.delenv(v, raising=False)
    s = LabService(bench, tmp_path, approver_config=ApproverConfig())
    pid = s.plan_assay(samples(3))["plan_id"]
    rid = s.request_run_approval(pid)["request_id"]
    assert s.run_plan(pid, rid)["status"] == "refused"


def test_n4_deleting_the_claim_file_does_not_re_enable_the_approval(tmp_path):
    from brc_lab.approvals import ApprovalError, ApprovalStore
    s = ApprovalStore(tmp_path)
    r = s.create_pending("plan-1", "h" * 64, "agent", "x")
    s.claim(r["request_id"])
    assert s.load(r["request_id"])["status"] == "consumed"
    s._claim_path(r["request_id"]).unlink()
    import pytest
    with pytest.raises(ApprovalError, match="already used"):
        s.check_for_run(r["request_id"], "plan-1", "h" * 64)
