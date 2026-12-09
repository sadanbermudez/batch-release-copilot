"""Security fixes F1 (see docs/security/fixes.md): requester carried through, e-signature step, decision identity,
allow-list validity, hash chain, retention properties, grants."""
import datetime as dt
import json
import types

import pytest

from brc.agent import agent as agent_mod
from brc.agent import tables
from brc.agent.approvals import (
    GENESIS,
    MEANINGS,
    Forbidden,
    MemoryStore,
    SqlStore,
    canon_ts,
    decide,
    draft_sha256,
    row_hash,
    verify_chain,
)
from brc.agent.backends import LocalBackend
from brc.agent.identity import MissingRequester, normalise_identity, requester_from_inputs
from brc.agent.setup_approvals import PLACEHOLDER_APPROVERS, ensure_table, grant_statements, seed_approvers

DRAFT = json.dumps({"batch_id": "B26-0128", "description": "d", "impact_assessment": "i", "proposed_capa": ["c"]})
OK = dt.datetime(2026, 12, 9, 10, 0, tzinfo=dt.timezone.utc)


def req(rid="r1", by="alice@x.org", sub="service:deviation-agent", draft=DRAFT):
    return {"request_id": rid, "requested_by": by, "submitted_by": sub, "draft_json": draft}


def sign(store, user, rid, decision="APPROVED", reason="ok", **kw):
    args = {"meaning": MEANINGS[decision], "confirm_identity": user,
            "draft_hash": draft_sha256((store.get_request(rid) or {}).get("draft_json"))}
    args.update(kw)
    return decide(store, user, rid, decision, reason, **args)


# ---- 1. requester is carried from the App through the endpoint into the request row ----
def _fake_chat_with_submit():
    def call(name, args, i):
        return types.SimpleNamespace(id=f"c{i}", function=types.SimpleNamespace(name=name, arguments=json.dumps(args)))
    final = {"hypotheses": [], "security_notes": [], "refusal": None}
    script = [
        types.SimpleNamespace(content=None, tool_calls=[call("draft_report", {
            "batch_id": "B26-0128", "proposed_root_cause_category": "documentation_error", "description": "d",
            "investigation": "i", "impact_assessment": "n", "proposed_capa": [], "citations": []}, 1)]),
        types.SimpleNamespace(content=None, tool_calls=[call("submit_for_approval", {"draft_id": "DRAFT-1"}, 2)]),
        types.SimpleNamespace(content=json.dumps(final), tool_calls=None)]

    class FakeChat:
        def __init__(self, endpoint, client=None, max_tokens=0):
            self.in_tokens = self.out_tokens = self.calls = 0
            self.llm_seconds, self.i = 0.0, 0

        def __call__(self, messages, tools=None):
            m = script[min(self.i, len(script) - 1)]
            self.i += 1
            self.calls += 1
            return m

        def cost_usd(self):
            return 0.0
    return FakeChat


def _predict(custom_inputs, monkeypatch):
    import mlflow
    from mlflow.types.responses import ResponsesAgentRequest

    from brc.agent.responses_agent import DeviationAgent
    mlflow.tracing.disable()
    monkeypatch.setattr(agent_mod, "Chat", _fake_chat_with_submit())
    a = DeviationAgent()
    a._backend = LocalBackend()
    r = a.predict(ResponsesAgentRequest(input=[{"role": "user", "content": "Batch B26-0128: test"}],
                                        custom_inputs=custom_inputs))
    return a._backend, json.loads(r.output[0].content[0]["text"])


def test_endpoint_request_row_carries_the_signed_in_requester_and_they_cannot_approve(monkeypatch):
    backend, out = _predict({"requested_by": "  Alice@X.org "}, monkeypatch)
    assert out["approval"]["status"] == "PENDING"
    assert backend.queue[-1]["requested_by"] == "alice@x.org"          # before the fix: service:deviation-agent
    store = MemoryStore(approvers=["alice@x.org"], requests=[dict(backend.queue[-1])])
    with pytest.raises(Forbidden) as e:
        sign(store, "alice@x.org", backend.queue[-1]["request_id"])
    assert "own request" in str(e.value)


@pytest.mark.parametrize("ci", [None, {}, {"requested_by": ""}, {"requested_by": "service:deviation-agent"},
                                {"requested_by": "not-an-email"}])
def test_endpoint_refuses_when_identity_is_missing(ci, monkeypatch):
    backend, out = _predict(ci, monkeypatch)
    assert out["approval"]["status"] == "NOT_SUBMITTED" and out["refusal"] and backend.queue == []


def test_requester_from_inputs_raises():
    with pytest.raises(MissingRequester):
        requester_from_inputs({})
    assert requester_from_inputs({"requested_by": "A@B.co"}) == "a@b.co"


def test_app_sends_requested_by_to_the_endpoint():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "app" / "app.py").read_text(encoding="utf-8")
    assert '"custom_inputs": {"requested_by": who}' in src


@pytest.mark.parametrize("alias", ["ALICE@x.org", " alice@x.org ", "alice@x.org\u200b", "ａlice@x.org"])
def test_requester_check_is_normalised(alias):
    s = MemoryStore(approvers=["alice@x.org"], requests=[req()])
    with pytest.raises(Forbidden) as e:
        sign(s, alias, "r1")
    assert e.value.status == 403 and not s.decisions


def test_normalise_identity():
    assert normalise_identity("\ufeffBob@X.ORG ") == "bob@x.org"


# ---- 3. e-signature step ----
def test_signature_requires_reentered_identity_meaning_and_matching_hash():
    s = MemoryStore(approvers=["bob@x.org"], requests=[req()])
    with pytest.raises(Forbidden):
        sign(s, "bob@x.org", "r1", confirm_identity="someone@else.org")
    with pytest.raises(Forbidden):
        sign(s, "bob@x.org", "r1", meaning="")
    with pytest.raises(Forbidden):
        sign(s, "bob@x.org", "r1", meaning=MEANINGS["REJECTED"])          # meaning must match the decision
    with pytest.raises(Forbidden) as e:
        sign(s, "bob@x.org", "r1", draft_hash=draft_sha256("another draft"))
    assert e.value.status == 409 and not s.decisions
    row = sign(s, "bob@x.org", "r1", now=OK)
    assert row["meaning"] == "Reviewed and approved for submission to QMS"
    assert row["draft_sha256"] == draft_sha256(DRAFT) and row["decided_at"] == "2026-12-09T10:00:00.000000Z"


def test_decide_cannot_be_called_without_the_signature_arguments():
    s = MemoryStore(approvers=["bob@x.org"], requests=[req()])
    with pytest.raises(TypeError):
        decide(s, "bob@x.org", "r1", "APPROVED", "ok")  # type: ignore[call-arg]


# ---- 5. success means THIS decision row was written ----
def test_loser_of_a_race_is_told_it_lost():
    class Racy(MemoryStore):
        def insert_decision(self, row):          # someone else's decision lands first; ours is blocked
            self.decisions.append(dict(row, decision_id="other", approver="carol@x.org", seq=1, row_hash="z"))
            return super().insert_decision(row)
    s = Racy(approvers=["bob@x.org"], requests=[req()])
    with pytest.raises(Forbidden) as e:
        sign(s, "bob@x.org", "r1")
    assert e.value.status == 409
    assert all(d["approver"] != "bob@x.org" for d in s.decisions)


def test_sql_store_matches_on_decision_id_not_on_request():
    seen = []

    def sql(stmt, params=None):
        seen.append((stmt, params))
        if "WHERE decision_id = :id" in stmt:
            return []                            # our row is not there
        return [{"x": 1}] if stmt.startswith("SELECT 1") else []   # but the request HAS a decision (someone else's)
    row = {"decision_id": "mine", "request_id": "r1", "decision": "APPROVED", "approver": "b@x.org", "reason": "r",
           "decided_at": "2026-12-09T10:00:00.000000Z", "meaning": "m", "draft_sha256": "h", "seq": 1,
           "prev_hash": GENESIS, "row_hash": "x"}
    assert SqlStore(sql, "c.s").insert_decision(row) is False


# ---- 6. allow-list: validity window ----
def test_revoked_or_not_yet_valid_approver_cannot_decide():
    past, future = OK - dt.timedelta(days=1), OK + dt.timedelta(days=1)
    now = dt.datetime.now(dt.timezone.utc)
    s = MemoryStore(approvers=[("gone@x.org", now - dt.timedelta(days=9), now - dt.timedelta(days=1)),
                               ("new@x.org", now + dt.timedelta(days=1), None),
                               ("ok@x.org", now - dt.timedelta(days=1), None)], requests=[req()])
    for who in ("gone@x.org", "new@x.org"):
        with pytest.raises(Forbidden) as e:
            sign(s, who, "r1")
        assert e.value.status == 403
    assert sign(s, "ok@x.org", "r1")["approver"] == "ok@x.org"
    assert past < future


def test_sql_checks_validity_in_the_decision_insert():
    seen = []
    SqlStore(lambda st, p=None: seen.append(st) or [], "c.s").insert_decision({
        "decision_id": "d", "request_id": "r", "decision": "APPROVED", "approver": "a@x.org", "reason": "r",
        "decided_at": "2026-12-09T10:00:00Z", "meaning": "m", "draft_sha256": "h", "seq": 1, "prev_hash": GENESIS,
        "row_hash": "x"})
    assert "a.valid_to IS NULL OR a.valid_to > current_timestamp()" in seen[0]


def test_seed_is_placeholder_role_accounts_and_idempotent():
    rows, calls = [], []

    def sql(stmt, params=None):
        calls.append(stmt)
        if stmt.startswith("SELECT"):
            return [{"x": 1}] if params["e"] in rows else []
        if stmt.startswith("INSERT"):
            rows.append(params["e"])
        return []
    assert seed_approvers(sql, "c.s") == PLACEHOLDER_APPROVERS
    assert seed_approvers(sql, "c.s") == []
    assert all(e.endswith("@example.com") for e in PLACEHOLDER_APPROVERS)


def test_no_personal_email_in_code_or_config():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    files = [*(root / "src").rglob("*.py"), *(root / "app").glob("*"), root / "databricks" / "04_build_kb.py",
             *(root / "scripts").glob("*approv*"), *(root / "scripts").glob("*chain*")]
    hits = [str(p) for p in files if p.is_file() and "sadanbermudez" in p.read_text(encoding="utf-8", errors="ignore")]
    assert not hits, hits


# ---- 7. hash chain ----
def _chain(n=3):
    s = MemoryStore(approvers=["bob@x.org"], requests=[req(f"r{i}") for i in range(n)])
    for i in range(n):
        sign(s, "bob@x.org", f"r{i}", reason=f"reason {i}", now=OK + dt.timedelta(minutes=i))
    return s


def test_chain_is_intact_and_each_row_points_at_the_previous():
    rows = _chain().chain_rows()
    assert verify_chain(rows) == [] and rows[0]["prev_hash"] == GENESIS
    assert rows[1]["prev_hash"] == rows[0]["row_hash"]


def test_chain_detects_edit_delete_reorder_and_fork():
    good = _chain().chain_rows()
    edited = [dict(r) for r in good]
    edited[1]["decision"] = "REJECTED"
    assert any("altered" in p for p in verify_chain(edited))
    assert any("expected" in p or "prev_hash" in p for p in verify_chain([good[0], good[2]]))   # middle row deleted
    swapped = [dict(good[0]), dict(good[1], seq=3), dict(good[2], seq=2)]
    assert verify_chain(swapped)
    assert verify_chain(good + [dict(good[1])])                                                   # fork / duplicate seq


def test_chain_hash_is_recomputable_from_text_timestamps():
    r = _chain(1).chain_rows()[0]
    sql_style = dict(r, decided_at="2026-12-09 10:00:00")        # how a SQL API may return the time
    assert row_hash(r["prev_hash"], sql_style) == r["row_hash"]
    assert canon_ts("2026-12-09T10:00:00.5Z") == "2026-12-09T10:00:00.500000Z"


# ---- 7. retention properties and migration; 2. grants ----
def test_audit_tables_set_retention_explicitly():
    for t in tables.APPEND_ONLY:
        p = tables.table_props(t)
        assert p["delta.appendOnly"] == "true"
        assert p["delta.logRetentionDuration"] == p["delta.deletedFileRetentionDuration"] == "interval 3650 days"


def test_old_tables_are_migrated_by_adding_columns_only():
    old = [(c, t) for c, t in tables.APPROVAL_DECISIONS[:6]]
    stmts = tables.migration_statements("c.s", "approval_decisions", old)
    assert len(stmts) == 1 and stmts[0].startswith("ALTER TABLE c.s.approval_decisions ADD COLUMNS")
    assert tables.migration_statements("c.s", "approval_decisions", list(reversed(old))) == []


def test_ensure_table_runs_migration_and_properties():
    ran = []

    def sql(stmt, params=None):
        ran.append(stmt)
        if stmt.startswith("DESCRIBE"):
            return [{"col_name": c, "data_type": t} for c, t in tables.APPROVAL_DECISIONS[:6]]
        return []
    ensure_table(sql, "c.s", "approval_decisions")
    assert any("ADD COLUMNS" in s for s in ran)
    assert any("SET TBLPROPERTIES" in s and "logRetentionDuration" in s for s in ran)


def test_grants_split_agent_writes_requests_app_writes_decisions():
    g = grant_statements("c.s", "app-sp", "agent-sp")
    assert "GRANT MODIFY ON TABLE c.s.approval_decisions TO `app-sp`" in g
    assert "GRANT MODIFY ON TABLE c.s.approval_requests TO `agent-sp`" in g
    assert not any(s.startswith("GRANT MODIFY") and "approval_requests" in s and "app-sp" in s for s in g)
    assert not any(s.startswith("GRANT MODIFY") and ("approval_decisions" in s or "approvers" in s) and "agent-sp" in s
                   for s in g)


# ---- deployed endpoint path: the endpoint writes nothing, the App records the request as the signed-in user ----
def test_deferred_backend_writes_nothing_and_hands_the_row_to_the_app(monkeypatch):
    import mlflow
    from mlflow.types.responses import ResponsesAgentRequest

    from brc.agent.backends import DeferredQueueBackend, request_insert
    from brc.agent.responses_agent import DeviationAgent
    mlflow.tracing.disable()
    monkeypatch.setattr(agent_mod, "Chat", _fake_chat_with_submit())
    local = LocalBackend()
    b = DeferredQueueBackend.__new__(DeferredQueueBackend)        # no Databricks client in unit tests
    b.pending = []
    for attr in ("search", "get_batch", "soft_sensor"):
        setattr(b, attr, getattr(local, attr))
    a = DeviationAgent()
    a._backend = b
    r = a.predict(ResponsesAgentRequest(input=[{"role": "user", "content": "Batch B26-0128: t"}],
                                        custom_inputs={"requested_by": "Alice@x.org"}))
    out = json.loads(r.output[0].content[0]["text"])
    row = out["queue_row"]
    assert out["approval"]["status"] == "PENDING" and row["request_id"] == out["approval"]["request_id"]
    assert "requested_by" not in row                                # the endpoint does not decide who requested
    assert ":q" in request_insert("c.s") and "requested_by" in request_insert("c.s")


def test_app_records_the_request_with_the_header_identity():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "app" / "app.py").read_text(encoding="utf-8")
    assert '"q": who, "s": "service:deviation-agent"' in src
