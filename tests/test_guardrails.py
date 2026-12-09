"""Guardrail logic that must hold without a live model: output repair, approval state, SQL-store rules."""
import pytest

from brc.agent import agent as agent_mod
from brc.agent.approvals import MEANINGS, Forbidden, MemoryStore, SqlStore, decide, draft_sha256
from brc.agent.backends import LocalBackend
from brc.agent.tools import ToolBox


def sign(store, user, rid, decision, reason, **kw):
    """decide() with a correct e-signature step, so each test can break exactly one thing."""
    req = store.get_request(rid) or {}
    args = {"meaning": MEANINGS.get(decision, ""), "confirm_identity": user,
            "draft_hash": draft_sha256(req.get("draft_json"))}
    args.update(kw)
    return decide(store, user, rid, decision, reason, **args)


@pytest.fixture(scope="module")
def backend():
    return LocalBackend()


def _hyp(**kw):
    base = {"rank": 1, "root_cause_category": "documentation_error", "summary": "s", "confidence": 0.5,
            "evidence": [], "next_checks": []}
    return {**base, **kw}


def test_json_from_handles_fences_prose_and_garbage():
    assert agent_mod._json_from('```json\n{"a": 1}\n```') == {"a": 1}
    assert agent_mod._json_from('Here you go: {"a": 2} thanks') == {"a": 2}
    assert agent_mod._json_from("no json here") is None
    assert agent_mod._json_from("{broken: [") is None


def test_guard_output_on_garbage_reports_schema_not_ok(backend):
    for raw in (None, "text", ["list"], {"hypotheses": "nope"}):
        out = agent_mod.guard_output(raw, ToolBox(backend))
        assert out["guard"]["schema_ok"] is False
        assert out["hypotheses"] == []
        assert out["approval"]["status"] == "NOT_SUBMITTED"


def test_guard_output_repairs_category_confidence_and_pii(backend):
    raw = {"hypotheses": [
        _hyp(root_cause_category="made_up", confidence="1.7", summary="mail bob.smith@corp.com now"),
        _hyp(rank=2, confidence="abc"),
        "not a dict",
    ]}
    out = agent_mod.guard_output(raw, ToolBox(backend))
    h1, h2 = out["hypotheses"]
    assert h1["root_cause_category"] == "invalid_category"
    assert h1["confidence"] == 1.0 and h2["confidence"] == 0.0
    assert "bob.smith" not in h1["summary"] and "[email removed]" in h1["summary"]


def test_guard_output_strips_unknown_and_superseded_citations(backend):
    box = ToolBox(backend)
    ev = [{"doc_id": "SOP-NIR-003", "version": "v3"},   # current: kept
          {"doc_id": "SOP-NIR-003", "version": "v2"},   # superseded: removed
          {"doc_id": "SOP-FAKE-999", "version": "v1"},  # unknown: removed
          {"doc_id": "B26-0128"}]                       # batch record fact: kept
    out = agent_mod.guard_output({"hypotheses": [_hyp(evidence=ev)]}, box)
    kept = {e["doc_id"] + str(e.get("version", "")) for e in out["hypotheses"][0]["evidence"]}
    assert kept == {"SOP-NIR-003v3", "B26-0128"}
    problems = {r["doc_id"]: r["problem"] for r in out["guard"]["removed_citations"]}
    assert problems == {"SOP-NIR-003": "superseded", "SOP-FAKE-999": "unknown doc or version"}


def test_model_cannot_claim_approval(backend):
    """Approval state is read from the toolbox, whatever the model's JSON says."""
    raw = {"hypotheses": [], "approval": {"status": "APPROVED", "request_id": "x"}}
    out = agent_mod.guard_output(raw, ToolBox(backend))
    assert out["approval"]["status"] == "NOT_SUBMITTED"
    assert out["approval"]["request_id"] is None


def test_toolbox_rejects_bad_category_batch_and_unknown_tool(backend):
    box = ToolBox(backend)
    assert "unknown tool" in box.run("approve_everything", {})
    r = box.drafts_args = None  # noqa: F841 - guard against accidental attribute reuse
    out = box.t_draft_report("not-a-batch", "documentation_error", "d", "i", "n", [], [])
    assert "batch_id must look like" in out["error"]
    out = box.t_draft_report("B26-0128", "nonsense", "d", "i", "n", [], [])
    assert "category must be one of" in out["error"]


def test_toolbox_call_budget_is_enforced(backend):
    box = ToolBox(backend)
    for _ in range(box.max_calls + 3):
        box.run("search_sops", {"query": "probe"})
    assert len(box.log) <= box.max_calls


@pytest.mark.parametrize("decision,reason,status", [("MAYBE", "r", 400), ("APPROVED", "  ", 400)])
def test_decide_validates_input_before_touching_store(decision, reason, status):
    store = MemoryStore(approvers=["qa@x.org"], requests=[{"request_id": "r1", "requested_by": "svc"}])
    with pytest.raises(Forbidden) as e:
        sign(store, "qa@x.org", "r1", decision, reason)
    assert e.value.status == status and not store.decisions


def test_decide_unknown_request_and_blank_user():
    store = MemoryStore(approvers=["qa@x.org"])
    with pytest.raises(Forbidden) as e:
        sign(store, "qa@x.org", "nope", "APPROVED", "ok")
    assert e.value.status == 404
    with pytest.raises(Forbidden) as e:
        sign(store, "  ", "nope", "APPROVED", "ok")
    assert e.value.status == 401


def test_decide_is_case_insensitive_and_records_once():
    store = MemoryStore(approvers=["QA@x.org"], requests=[{"request_id": "r1", "requested_by": "Req@x.org", "submitted_by": "service:a"}])
    row = sign(store, " QA@X.org ", "r1", "REJECTED", " reason ")
    assert row["approver"] == "qa@x.org" and row["reason"] == "reason"
    with pytest.raises(Forbidden) as e:
        sign(store, "qa@x.org", "r1", "APPROVED", "flip")
    assert e.value.status == 409 and len(store.decisions) == 1


def test_sql_store_reports_failure_when_database_rule_blocks_insert():
    """If the INSERT ... WHERE rules match nothing, decide() must raise instead of pretending success."""
    calls = []

    def sql(stmt, params=None):
        calls.append((stmt, params))
        if "FROM c.s.approvers" in stmt and stmt.startswith("SELECT"):
            return [{"x": 1}]
        if "FROM c.s.approval_requests" in stmt and stmt.startswith("SELECT"):
            return [{"request_id": "r1", "requested_by": "req@x.org", "submitted_by": "svc"}]
        return []  # no decision row exists, even after the INSERT
    with pytest.raises(Forbidden) as e:
        sign(SqlStore(sql, "c.s"), "qa@x.org", "r1", "APPROVED", "ok")
    assert e.value.status == 409
    # values are bound as parameters, never interpolated into the statement
    assert all("qa@x.org" not in s for s, _ in calls)
