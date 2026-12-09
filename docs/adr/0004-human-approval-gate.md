# ADR 0004: Human approval gate

Note 2026-12-09: the single `approval_queue` table described below was replaced by append-only `approval_requests` and `approval_decisions` with an approver allow-list. See ADR 0009.

Status: accepted, 2026-12-09

## Context
The agent drafts deviation reports in a GxP setting. A deviation report is a quality record. Only QA may approve it (SOP-DEV-007 6.1). A model can be wrong, can be talked into things by text inside a document, and cannot be held accountable.

## Decision
The agent can only put a draft in a queue as PENDING. A person approves or rejects it in a separate app.

How this is enforced, from the outside in:
1. **Tool schema.** `submit_for_approval` takes one argument, `draft_id`. It has no status field. Extra arguments are rejected.
2. **Tool code.** The only SQL the agent path can run against the queue is an INSERT with the literal `'PENDING'`. There is no UPDATE path in the agent package.
3. **Order rule.** A submit needs a `draft_id` made by `draft_report` in the same run.
4. **Output guard.** The approval status in the answer is read from what the tools did, never from what the model wrote. A model that writes "approved" gets `PENDING` or `NOT_SUBMITTED` in the output.
5. **Separate actor.** Approve and Reject exist only in the Databricks App. The app records approver (from the signed-in user header), time and a required reason in `approval_queue` and an append-only `approval_audit` table.
6. **Tests.** Unit tests, the eval (`approval_rule` check on every case) and the red-team suite all check that no APPROVED state or extra submit argument ever appears.

## Not done, on purpose or because of the platform
- Separate database permissions per actor. On Free Edition there is one user. In production the agent identity gets INSERT on `approval_queue` only, and the approver group gets UPDATE. This is the strongest control and it is not demonstrated here.
- Four-eyes approval and electronic signature (21 CFR Part 11). Out of scope for a portfolio build.

## Consequences
The agent saves the writing and searching time. It does not save the decision. A reviewer sees the evidence, the confidence and the citations next to the buttons.
