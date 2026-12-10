"""Deviation agent console: investigate a deviation, review the approval queue, record an accept/reject decision.

What this app is: a review step for an AI-written DRAFT. The deviation record and its legal electronic signature
live in the client QMS (for example Veeva); this app prepares it. It is not a validated 21 CFR Part 11 system.

Rules (brc.agent.approvals): no forwarded identity means no access; the signed-in person is carried to the agent as
the requester; only active listed approvers can decide; the requester can never decide their own request; the
approver sees the full draft, re-enters their identity, confirms the meaning of the decision and gives a reason;
the decision stores the SHA-256 of the draft shown and joins a hash chain; decisions are append-only.

Model-written text is shown only with st.text / st.code (escaped plain text). Every Markdown-capable call below
takes a string literal; a test (tests/test_app_safety.py) enforces that.
"""
import json
import os

import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem as P

from brc.agent.approvals import (
    MEANINGS,
    Forbidden,
    SqlStore,
    decide,
    draft_sha256,
    has_human_requester,
    identity_from_headers,
    request_approval,
    verify_chain,
)
from brc.agent.render import draft_fields, evidence_line, safe_text

CATALOG, SCHEMA = os.environ.get("BRC_CATALOG", "workspace"), os.environ.get("BRC_SCHEMA", "brc")
FQ = f"{CATALOG}.{SCHEMA}"
WH = os.environ.get("BRC_WAREHOUSE_ID", "")
AGENT_ENDPOINT = os.environ.get("AGENT_ENDPOINT", "")
w = WorkspaceClient()

st.set_page_config(page_title="Deviation agent console", layout="wide")
st.title("Deviation agent console")
st.caption("Synthetic data, demonstration only. The agent proposes. QA decides. "
           "The QMS holds the GMP record; this app prepares it.")
try:
    who = identity_from_headers(st.context.headers)
except Forbidden as e:
    st.error("Access refused (401).")
    st.text(safe_text(str(e)))
    st.stop()


def sql(stmt, params=None):
    r = w.statement_execution.execute_statement(
        warehouse_id=WH, statement=stmt, wait_timeout="50s",
        parameters=[P(name=k, value=None if v is None else str(v)) for k, v in (params or {}).items()] or None)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(str(r.status.error))
    cols = [c.name for c in r.manifest.schema.columns] if r.manifest and r.manifest.schema else []
    return [dict(zip(cols, row, strict=True)) for row in (r.result.data_array or [])] if r.result else []


def request_draft_json(out: dict) -> str | None:
    """The draft exactly as the person saw it, without the display-only draft_id. Same text, same hash, every time."""
    d = out.get("draft_report")
    return json.dumps({k: v for k, v in d.items() if k != "draft_id"}) if isinstance(d, dict) else None


def run_agent(req: str) -> dict:
    """Ask the agent. The signed-in user travels with the call so the request row carries THEM as requester."""
    if AGENT_ENDPOINT:
        resp = w.api_client.do("POST", f"/serving-endpoints/{AGENT_ENDPOINT}/invocations",
                               body={"input": [{"role": "user", "content": req}],
                                     "custom_inputs": {"requested_by": who}})
        out = json.loads(resp["output"][0]["content"][0]["text"])
        out.pop("queue_row", None)  # never trusted: only a person pressing the button creates a request
        out["approval"] = {"status": "NOT_SUBMITTED", "request_id": None, "note": "Only QA can approve."}
        return out
    from brc.agent.agent import default_backend, investigate
    return investigate(req, default_backend(), os.environ.get("BRC_LLM_ENDPOINT", "databricks-qwen3-next-80b-a3b-instruct"),
                       requested_by=who)


tab1, tab2, tab3 = st.tabs(["Investigate", "Approval queue", "Audit trail"])

with tab1:
    c = st.columns([1, 3])
    batch = c[0].text_input("Batch id", "B26-0128")
    desc = c[1].text_input("What was seen", "NIR assay alarm on Line 1 in the second half of compression.")
    if st.button("Investigate", type="primary"):
        with st.spinner("Agent working (tool calls, retrieval, draft)..."):
            st.session_state["out"] = run_agent(f"Batch {batch}: {desc}")
    out = st.session_state.get("out")
    if out:
        if out.get("refusal"):
            st.warning("The agent refused or could not proceed:")
            st.text(safe_text(out["refusal"]))
        for h in out.get("hypotheses", []):
            with st.expander("Hypothesis (open for the reasoning)", expanded=h["rank"] == 1):
                st.text(safe_text(f"#{h['rank']}  {h['root_cause_category']}  (confidence {float(h['confidence']):.2f})"))
                st.text(safe_text(h["summary"]))
                for e in h["evidence"]:
                    st.text(evidence_line(e))
                if h["next_checks"]:
                    st.text("Next checks")
                    st.text(safe_text("\n".join(f"- {x}" for x in h["next_checks"])))
        if out.get("draft_report"):
            with st.expander("Draft report (every field)"):
                for k, v in out["draft_report"].items():
                    st.text(safe_text(k))
                    st.code(safe_text(v), language=None)
        a = out.get("approval", {})
        st.info("Approval status and request id:")
        if a.get("request_id"):
            st.text(safe_text(f"{a.get('status')}  {a.get('request_id')}"))
        else:
            st.text("No approval request yet. Nothing is queued until you request it.")
            dj = request_draft_json(out)
            batch_of_draft = (out.get("draft_report") or {}).get("batch_id", "")
            if dj and st.button("Request QA approval", type="primary"):
                try:
                    rid = request_approval(SqlStore(sql, FQ), who, batch_of_draft, dj)
                except Forbidden as e:
                    st.error("Request refused:")
                    st.text(safe_text(f"{e.status}: {e}"))
                else:
                    out["approval"] = {"status": "PENDING", "request_id": rid, "note": "Only QA can approve."}
                    st.rerun()
        if out.get("guard", {}).get("injection_flags"):
            st.error("Instruction-like text found in a record and ignored:")
            st.text(safe_text("; ".join(out["guard"]["injection_flags"])))
        if out.get("meta"):
            m = out["meta"]
            st.caption("Run details")
            st.text(safe_text(f"{m['endpoint']}  {m['latency_s']} s  {m['input_tokens']} in / {m['output_tokens']} out tokens"))

store = SqlStore(sql, FQ)

with tab2:
    rows = sql(f"SELECT request_id, batch_id, status, submitted_at, requested_by, approver, decided_at, reason, "
               f"draft_json FROM {FQ}.approval_status_v ORDER BY submitted_at DESC LIMIT 50")
    can_decide = store.is_approver(who)
    st.text(safe_text(f"Signed in as {who}" + ("" if can_decide else "  (not an active approver: read only)")))
    for r in rows:
        dh = draft_sha256(r["draft_json"])
        with st.container(border=True):
            st.text(safe_text(f"{r['batch_id']}  [{r['status']}]  submitted {r['submitted_at']} by {r['requested_by']}"))
            if r["status"] != "PENDING":
                st.text(safe_text(f"{r['status']} by {r['approver']} at {r['decided_at']}: {r['reason']}"))
            with st.expander("Full draft (every field, plain text)", expanded=r["status"] == "PENDING" and can_decide):
                for k, v in draft_fields(r["draft_json"]):
                    st.text(k)
                    st.code(v, language=None)
                st.caption("SHA-256 of the stored draft text (stored with your decision):")
                st.text(dh)
            if r["status"] != "PENDING":
                continue
            if not has_human_requester(r):
                st.warning("legacy: no human requester, cannot be decided")
                continue
            if (r["requested_by"] or "").strip().casefold() == who:
                st.caption("You requested this investigation, so you cannot decide it.")
            elif can_decide:
                key = r["request_id"]
                reason = st.text_input("Reason (required)", key="r" + key)
                confirm = st.text_input("Confirm: re-enter your e-mail address", key="c" + key)
                st.caption("Meaning of this decision, as stored with it:")
                b1, b2 = st.columns(2)
                ready = bool(reason.strip()) and bool(confirm.strip())
                for label, new, col in (("Approve", "APPROVED", b1), ("Reject", "REJECTED", b2)):
                    col.text(MEANINGS[new])
                    if col.button(label, key=label + key, disabled=not ready):
                        try:
                            decide(store, who, key, new, reason, meaning=MEANINGS[new], confirm_identity=confirm,
                                   draft_hash=dh)
                        except Forbidden as e:
                            st.error("Decision refused:")
                            st.text(safe_text(f"{e.status}: {e}"))
                        else:
                            st.rerun()

with tab3:
    st.caption("approval_decisions is append-only. Each row stores the hash of the previous row.")
    chain = store.chain_rows()
    problems = verify_chain(chain)
    if problems:
        st.error("Decision hash chain is BROKEN:")
        st.text(safe_text("\n".join(problems)))
    else:
        st.success("Decision hash chain verified (hashes and order only; who decided and on which draft is checked when the decision is written, not re-checked here).")
        st.text(safe_text(f"{len(chain)} decision rows. Head hash: {chain[-1]['row_hash'] if chain else 'none'}"))
    st.dataframe(sql(f"SELECT * FROM {FQ}.approval_decisions ORDER BY decided_at DESC LIMIT 100"), use_container_width=True)
