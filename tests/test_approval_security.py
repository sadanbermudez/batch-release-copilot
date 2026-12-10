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
    import subprocess
    tracked = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout.split()
    files = [root / f for f in tracked] or [*(root / "src").rglob("*.py"), *(root / "app").glob("*")]
    needles = ["@" + "gmail.com", "sadan" + "bermudez", "dbc-" + "WORKSPACE", "C:/" + "Users/", "C:\\" + "Users\\",
               "c0244425" + "9001a988", "74746471" + "36057296"]  # warehouse id, workspace id (re-audit 2c)
    hits = [str(p) for p in files if p.is_file() and p.suffix not in (".png", ".jpg", ".whl", ".parquet")
            and any(n in p.read_text(encoding="utf-8", errors="ignore") for n in needles)]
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


def test_grants_agent_has_no_write_app_writes_requests_and_decisions_only():
    g = grant_statements("c.s", "app-sp", "agent-sp")
    for t in ("approval_requests", "approval_decisions"):
        assert f"GRANT MODIFY ON TABLE c.s.{t} TO `app-sp`" in g
    assert not any(s.startswith("GRANT MODIFY") and "agent-sp" in s for s in g)
    assert not any(s.startswith("GRANT MODIFY") and "approvers" in s for s in g)


# ---- deployed endpoint path: the endpoint writes nothing and keeps nothing; a person starts the request ----
def _deferred_agent(monkeypatch, script_submits=True):
    import mlflow

    from brc.agent.backends import DeferredQueueBackend
    from brc.agent.responses_agent import DeviationAgent
    mlflow.tracing.disable()
    monkeypatch.setattr(agent_mod, "Chat", _fake_chat_with_submit())
    local = LocalBackend()
    b = DeferredQueueBackend.__new__(DeferredQueueBackend)        # no Databricks client in unit tests
    for attr in ("search", "get_batch", "soft_sensor"):
        setattr(b, attr, getattr(local, attr))
    a = DeviationAgent()
    a._backend = b
    return a


def _call(a, who):
    from mlflow.types.responses import ResponsesAgentRequest
    r = a.predict(ResponsesAgentRequest(input=[{"role": "user", "content": "Batch B26-0128: t"}],
                                        custom_inputs={"requested_by": who}))
    return json.loads(r.output[0].content[0]["text"])


def test_endpoint_returns_no_queue_row_and_no_internal_data(monkeypatch):
    out = _call(_deferred_agent(monkeypatch), "Alice@x.org")
    assert "queue_row" not in out and "evidence_log" not in out and "tool_args" not in out and "raw_final" not in out
    assert out["approval"] == {"status": "NOT_SUBMITTED", "request_id": None, "note": "Only QA can approve."}


def test_n1_one_users_draft_never_reaches_another_user(monkeypatch):
    """Re-audit N1: Alice's call submits; Bob's next call (same long-lived agent) must carry nothing of hers."""
    a = _deferred_agent(monkeypatch)
    _call(a, "alice@x.org")
    assert not hasattr(a._backend, "pending")
    monkeypatch.setattr(agent_mod, "Chat", _fake_chat_no_submit())
    out = _call(a, "bob@x.org")
    assert "queue_row" not in json.dumps(out) and out["approval"]["request_id"] is None


def _fake_chat_no_submit():
    final = {"hypotheses": [], "security_notes": [], "refusal": "out of scope"}

    class FakeChat:
        def __init__(self, endpoint, client=None, max_tokens=0):
            self.in_tokens = self.out_tokens = self.calls = 0
            self.llm_seconds = 0.0

        def __call__(self, messages, tools=None):
            return types.SimpleNamespace(content=json.dumps(final), tool_calls=None)

        def cost_usd(self):
            return 0.0
    return FakeChat


def test_request_id_must_be_unique_in_insert():
    st = MemoryStore()
    assert st.insert_request({"request_id": "x", "batch_id": "b", "draft_json": "a", "requested_by": "a@x.org",
                              "submitted_by": "s"})
    assert not st.insert_request({"request_id": "x", "batch_id": "b", "draft_json": "other", "requested_by": "b@x.org",
                                  "submitted_by": "s"})
    seen = []
    SqlStore(lambda q, p=None: seen.append(q) or [], "c.s").insert_request(
        {"request_id": "x", "batch_id": "b", "draft_json": "a", "requested_by": "a@x.org", "submitted_by": "s"})
    assert "x.request_id = :r" in seen[0]


def test_chain_flags_unsequenced_rows_and_two_decisions_per_request():
    st = MemoryStore(approvers=["b@x.org"], requests=[req("r1")])
    sign(st, "b@x.org", "r1")
    rows = st.chain_rows()
    assert verify_chain(rows) == []
    assert any("no sequence" in p for p in verify_chain(rows + [dict(rows[0], seq=None, decision_id="zz")]))
    two = dict(rows[0], seq=2, decision_id="d2", prev_hash=rows[0]["row_hash"])
    two["row_hash"] = row_hash(two["prev_hash"], two)
    assert any("one decision per request" in p for p in verify_chain(rows + [two]))


def test_app_never_records_a_queue_row():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "app" / "app.py").read_text(encoding="utf-8")
    assert "request_insert" not in src and "PENDING" in src


# ---- F5: defects seen in the live run (2026-12-09) ----
from brc.agent.approvals import LEGACY_NOTE, VOID, request_approval, void_request  # noqa: E402
from brc.agent.citations import fill_citations  # noqa: E402
from brc.agent.render import evidence_line  # noqa: E402


def test_f5_service_requested_request_can_never_be_decided():
    for by in ("service:deviation-agent", "", None, "not-an-email"):
        st = MemoryStore(approvers=["bob@x.org"], requests=[req("r9", by=by)])
        with pytest.raises(Forbidden, match="legacy"):
            sign(st, "bob@x.org", "r9")
        assert st.decisions == []


def test_f5_sql_decision_insert_requires_a_human_requester():
    seen = []
    st = SqlStore(lambda stmt, p=None: seen.append(stmt) or [], "c.s")
    st.insert_decision({"decision_id": "d", "request_id": "r", "decision": "APPROVED", "approver": "b@x.org",
                        "reason": "x", "decided_at": "2026-12-09T10:00:00Z", "meaning": "m", "draft_sha256": "h",
                        "seq": 1, "prev_hash": GENESIS, "row_hash": "z"})
    ins = seen[0]
    assert "RLIKE" in ins and "NOT startswith" in ins and "AND NOT (lower" not in ins and "approvers a" in ins


def test_f5_void_is_append_only_chained_and_only_for_no_human_requester():
    st = MemoryStore(approvers=["bob@x.org"], requests=[req("old", by="service:deviation-agent"), req("new")])
    row = void_request(st, "old")
    assert row["decision"] == VOID and st.requests["old"]["requested_by"] == "service:deviation-agent"
    assert verify_chain(st.chain_rows()) == []
    with pytest.raises(Forbidden):
        void_request(st, "old")  # already decided
    with pytest.raises(Forbidden):
        void_request(st, "new")  # human request is never voided
    assert sign(st, "bob@x.org", "new")["seq"] == 2 and verify_chain(st.chain_rows()) == []


def test_f5_sql_void_insert_skips_approver_rule_but_needs_no_human_requester():
    seen = []
    st = SqlStore(lambda stmt, p=None: seen.append(stmt) or [], "c.s")
    st.insert_decision({"decision_id": "d", "request_id": "r", "decision": VOID, "approver": "system:void-legacy",
                        "reason": "x", "decided_at": "2026-12-09T10:00:00Z", "meaning": "m", "draft_sha256": "h",
                        "seq": 1, "prev_hash": GENESIS, "row_hash": "z"})
    assert "AND NOT (lower" in seen[0] and "approvers a" not in seen[0]


def test_f5_request_approval_by_human_once_per_draft():
    st = MemoryStore()
    rid = request_approval(st, "Alice@x.org", "B26-0128", DRAFT)
    assert st.requests[rid]["requested_by"] == "alice@x.org"
    with pytest.raises(Forbidden, match="already"):
        request_approval(st, "alice@x.org", "B26-0128", DRAFT)
    with pytest.raises(Forbidden):
        request_approval(st, "service:deviation-agent", "B26-0128", DRAFT + " ")
    assert len(st.requests) == 1


def test_f5_sql_request_insert_is_guarded_by_draft_hash():
    seen = []
    st = SqlStore(lambda stmt, p=None: seen.append(stmt) or [], "c.s")
    st.insert_request({"request_id": "r", "batch_id": "b", "draft_json": DRAFT, "requested_by": "a@x.org",
                       "submitted_by": "service:brc-app"})
    assert "WHERE NOT EXISTS" in seen[0] and "sha2(x.draft_json, 256)" in seen[0]


EVID = [{"rank": 1, "evidence": [
    {"doc_id": "SOP-QA-001", "version": "v3", "section": "6.2", "fact": "f"},
    {"doc_id": "DEV-2026-007", "version": "-", "section": "all", "fact": "g"},
    {"doc_id": "SOP-QA-001", "version": "v3", "section": "6.2", "fact": "dup"}]}]


def test_f5_draft_citations_are_filled_from_evidence():
    d = fill_citations({"batch_id": "B26-0128", "citations": []}, EVID)
    assert d["citations"] == [{"doc_id": "SOP-QA-001", "version": "v3", "section": "6.2"},
                              {"doc_id": "DEV-2026-007", "section": "all"}]


def test_f5_guard_output_fills_draft_citations():
    box = types.SimpleNamespace(drafts={"DRAFT-1": {"batch_id": "B26-0128", "citations": []}}, submitted=[],
                                results=[], log=[], injection_flags=[],
                                citation_ok=lambda d, v: (True, ""))
    raw = {"hypotheses": [{"rank": 1, "root_cause_category": "documentation_error", "summary": "s", "confidence": 0.5,
                           "evidence": [{"doc_id": "SOP-QA-001", "version": "v3", "section": "6.2", "fact": "f"}]}]}
    out = agent_mod.guard_output(raw, box)
    assert out["draft_report"]["citations"]


def test_f5_evidence_line_renders_sections_properly():
    assert evidence_line({"doc_id": "B26-0128", "section": "all", "fact": "x"}) == "- B26-0128 (all sections): x"
    assert evidence_line({"doc_id": "SOP-QA-001", "version": "v3", "section": "6.2", "fact": "x"}) == \
        "- SOP-QA-001 v3 \u00a76.2: x"
    assert evidence_line({"doc_id": "B26-0128", "version": "-", "section": "", "fact": "x"}) == "- B26-0128: x"
    assert "sall" not in evidence_line({"doc_id": "B", "section": "all", "fact": "x"})


def test_f5_legacy_note_text():
    assert LEGACY_NOTE == "legacy: no human requester, cannot be decided"


def test_timestamps_survive_millisecond_round_trip_and_old_microsecond_rows_still_verify():
    from brc.agent.approvals import now_ms
    st = MemoryStore(approvers=["b@x.org"], requests=[req("r1")])
    sign(st, "b@x.org", "r1")
    row = st.decisions[0]
    assert canon_ts(row["decided_at"]).endswith("000Z") or len(canon_ts(now_ms())) == 27
    # a row hashed over microseconds, returned by the SQL API as milliseconds
    old = dict(row, decided_at="2026-12-09T21:06:19.606123Z")
    old["row_hash"] = row_hash(old["prev_hash"], old)
    assert verify_chain([dict(old, decided_at="2026-12-09T21:06:19.606Z")]) == []
    assert verify_chain([dict(old, decided_at="2026-12-09T21:06:19.607Z")]) != []


def test_chain_flags_a_decision_outside_the_chain_and_its_duplicate():
    from brc.agent.approvals import verify_chain
    rows = [{"decision_id": "d-x", "request_id": "r1", "seq": None}, {"decision_id": "d-y", "request_id": "r1", "seq": None}]
    problems = verify_chain(rows)
    assert any("no sequence number" in p for p in problems)
    assert any("request r1: 2 decisions" in p for p in problems)


# ---- re-audit 2b (night shift 2) ----
LEGACY_ID = "297664d4-1763-472a-a6a3-70b5fedbc850"


def test_h1_reused_legacy_id_does_not_hide_a_forged_decision():
    from brc.agent.approvals import verify_chain
    st = MemoryStore(approvers=["b@x.org"], requests=[req("r1")])
    sign(st, "b@x.org", "r1")
    rows = st.chain_rows()
    genuine = {"decision_id": LEGACY_ID, "request_id": "r0", "decision": "APPROVED", "seq": None,
               "decided_at": "2026-12-09T18:00:00Z"}
    assert verify_chain(rows + [genuine]) == []
    forged_new = dict(genuine, request_id="r7", decided_at="2026-12-11T09:00:00Z")
    assert any("no sequence number" in p for p in verify_chain(rows + [forged_new]))
    forged_old = dict(genuine, request_id="r7")
    problems = verify_chain(rows + [genuine, forged_old])
    assert any("used by 2 rows" in p for p in problems) and any("no sequence number" in p for p in problems)


def test_h1_sql_store_rows_without_seq_reach_the_check():
    from brc.agent.approvals import verify_chain
    st = SqlStore(lambda stmt, p=None: [{"decision_id": "zz", "request_id": "r1", "seq": None}], "c.s")
    rows = st.chain_rows()
    assert rows[0]["seq"] is None and any("no sequence number" in p for p in verify_chain(rows))


def test_h1_status_view_counts_only_chained_or_reviewed_legacy_rows():
    from brc.agent.approvals import sql_counted_decision
    cond = sql_counted_decision("d")
    assert cond.startswith("(d.seq IS NOT NULL OR ") and LEGACY_ID in cond and "d.decided_at < TIMESTAMP" in cond
    from pathlib import Path
    kb = (Path(__file__).resolve().parents[1] / "databricks" / "04_build_kb.py").read_text(encoding="utf-8")
    assert "sql_counted_decision('d')" in kb


def test_l3_non_integer_seq_is_reported_not_raised():
    from brc.agent.approvals import verify_chain
    assert any("not an integer" in p for p in verify_chain([{"decision_id": "d", "request_id": "r", "seq": "x"}]))


def test_m4_history_check_catches_overwrite_and_append_only_switch():
    ch = tables.check_history
    assert ch([("WRITE", {"mode": "Append"}), ("SET TBLPROPERTIES", {"properties": '{"delta.logRetentionDuration":"x"}'})]) == []
    assert ch([("WRITE", '{"mode":"Overwrite","partitionBy":"[]"}')]) == ["WRITE"]
    assert ch([("UNSET TBLPROPERTIES", {})]) == ["UNSET TBLPROPERTIES"]
    assert ch([("SET TBLPROPERTIES", {"properties": '{"delta.appendOnly":"false"}'})]) == ["SET TBLPROPERTIES"]
    assert ch(["CREATE OR REPLACE TABLE AS SELECT"]) == ["CREATE OR REPLACE TABLE AS SELECT"]


def test_n7_bidi_isolates_and_tag_characters_are_stripped():
    from brc.agent.identity import normalise_identity
    for s in ("agent\u2066", "ag\U000e0041ent", "agent\u2069", "ag\u034fent"):
        assert normalise_identity(s) == "agent"
