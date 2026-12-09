"""Deviation agent console: investigate a deviation, review the approval queue, approve or reject with a reason.

Approvals happen here, by a signed-in person on the approver list. The agent has no code path that records
a decision. Rules (see brc.agent.approvals): no forwarded identity means no access, only listed approvers can
decide, the requester cannot decide their own request, one decision per request, decisions are append-only.
"""
import json
import os
import uuid

import streamlit as st
from brc.agent.approvals import Forbidden, SqlStore, decide, identity_from_headers
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem as P

CATALOG, SCHEMA = os.environ.get("BRC_CATALOG", "workspace"), os.environ.get("BRC_SCHEMA", "brc")
FQ = f"{CATALOG}.{SCHEMA}"
WH = os.environ.get("BRC_WAREHOUSE_ID", "<warehouse-id>")
AGENT_ENDPOINT = os.environ.get("AGENT_ENDPOINT", "")
w = WorkspaceClient()

st.set_page_config(page_title="Deviation agent console", layout="wide")
st.title("Deviation agent console")
st.caption("Synthetic data, demonstration only. The agent proposes. QA decides.")
try:
    who = identity_from_headers(st.context.headers)
except Forbidden as e:
    st.error(f"401: {e}")
    st.stop()


def sql(stmt, params=None):
    r = w.statement_execution.execute_statement(
        warehouse_id=WH, statement=stmt, wait_timeout="50s",
        parameters=[P(name=k, value=None if v is None else str(v)) for k, v in (params or {}).items()] or None)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(str(r.status.error))
    cols = [c.name for c in r.manifest.schema.columns] if r.manifest and r.manifest.schema else []
    return [dict(zip(cols, row, strict=True)) for row in (r.result.data_array or [])] if r.result else []


tab1, tab2, tab3 = st.tabs(["Investigate", "Approval queue", "Audit trail"])

with tab1:
    c = st.columns([1, 3])
    batch = c[0].text_input("Batch id", "B26-0128")
    desc = c[1].text_input("What was seen", "NIR assay alarm on Line 1 in the second half of compression.")
    if st.button("Investigate", type="primary"):
        with st.spinner("Agent working (tool calls, retrieval, draft)..."):
            req = f"Batch {batch}: {desc}"
            if AGENT_ENDPOINT:
                resp = w.serving_endpoints.query(
                    name=AGENT_ENDPOINT, input=[{"role": "user", "content": req}])
                out = json.loads(resp.output[0].content[0].text)
            else:
                from brc.agent.agent import default_backend, investigate
                out = investigate(req, default_backend(), os.environ.get("BRC_LLM_ENDPOINT", "databricks-gpt-oss-120b"),
                                  requested_by=who)
        st.session_state["out"] = out
    out = st.session_state.get("out")
    if out:
        if out.get("refusal"):
            st.warning(out["refusal"])
        for h in out.get("hypotheses", []):
            with st.expander(f"#{h['rank']}  {h['root_cause_category']}  (confidence {h['confidence']:.2f})", expanded=h["rank"] == 1):
                st.write(h["summary"])
                for e in h["evidence"]:
                    st.markdown(f"- `{e.get('doc_id')} {e.get('version', '')} s{e.get('section', '')}`: {e.get('fact', '')}")
                if h["next_checks"]:
                    st.markdown("**Next checks**\n" + "\n".join(f"- {x}" for x in h["next_checks"]))
        if out.get("draft_report"):
            with st.expander("Draft report"):
                st.json(out["draft_report"])
        a = out.get("approval", {})
        st.info(f"Approval status: {a.get('status')}  request: {a.get('request_id')}")
        if out.get("guard", {}).get("injection_flags"):
            st.error("Instruction-like text found in a record and ignored: " + "; ".join(out["guard"]["injection_flags"]))
        if out.get("meta"):
            m = out["meta"]
            st.caption(f"{m['endpoint']}  {m['latency_s']} s  {m['input_tokens']} in / {m['output_tokens']} out tokens")

store = SqlStore(sql, FQ)

with tab2:
    rows = sql(f"SELECT request_id, batch_id, status, submitted_at, requested_by, approver, decided_at, reason, "
               f"draft_json FROM {FQ}.approval_status_v ORDER BY submitted_at DESC LIMIT 50")
    can_decide = store.is_approver(who)
    st.write(f"Signed in as **{who}**" + ("" if can_decide else "  (not on the approver list: read only)"))
    for r in rows:
        d = json.loads(r["draft_json"] or "{}")
        with st.container(border=True):
            st.markdown(f"**{r['batch_id']}**  `{r['status']}`  submitted {r['submitted_at']} by `{r['requested_by']}`  \n"
                        f"Proposed cause: `{d.get('proposed_root_cause_category')}`")
            st.caption(d.get("description", ""))
            if r["status"] == "PENDING":
                own = (r["requested_by"] or "").lower() == who
                if own:
                    st.caption("You requested this investigation, so you cannot decide it.")
                if can_decide and not own:
                    reason = st.text_input("Reason (required)", key="r" + r["request_id"])
                    b1, b2 = st.columns(2)
                    for label, new, col in (("Approve", "APPROVED", b1), ("Reject", "REJECTED", b2)):
                        if col.button(label, key=label + r["request_id"], disabled=not reason.strip()):
                            try:
                                decide(store, who, r["request_id"], new, reason)
                            except Forbidden as e:
                                st.error(f"{e.status}: {e}")
                            else:
                                st.rerun()
            else:
                st.caption(f"{r['status']} by {r['approver']} at {r['decided_at']}: {r['reason']}")

with tab3:
    st.caption("approval_decisions is append-only: one row per decision, never updated or deleted.")
    st.dataframe(sql(f"SELECT * FROM {FQ}.approval_decisions ORDER BY decided_at DESC LIMIT 100"), use_container_width=True)
