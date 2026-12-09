# Security audit findings: fix, test, status

Source: independent security review of the B2 / B5 / B1 / B3 / B6 snapshot (finding IDs H1 to L10). This table is maintained by fix pass F1 (B2 approval path, App, ADR 0004/0009). Items outside that scope are listed with their owner so nothing is silently dropped. Tests are in `tests/test_approval_security.py` (A), `tests/test_app_safety.py` (S), `tests/test_approvals.py` (P), `tests/test_guardrails.py` (G).

## What the approval record is, and is not
The client QMS (for example Veeva) holds the deviation record, the GMP record of truth and the legally binding electronic signature. This app prepares that record: it records a named, authorised reviewer's acceptance or rejection of an AI draft, with the meaning of the signature, a reason, the SHA-256 of the exact draft shown and a UTC time, in a hash-chained append-only table. It is **not a validated 21 CFR Part 11 signature system.**

## Free Edition limits (stated plainly)
- One human user. Two-person approval (requester != approver) is enforced and tested in code and inside the SQL INSERT, but not demonstrated with two real people.
- Separate agent and App identities: the serving endpoint runs as an automatic system identity that cannot be named in a GRANT, so it cannot be granted or revoked individually. The design therefore removes its write access by construction (it writes nothing; the App records the request). The App service principal has MODIFY on the two approval tables only (UC has no INSERT-only grant; `delta.appendOnly` rejects UPDATE and DELETE) and SELECT on the rest; `approvers` is read-only for it. A granting attempt to `account users` to make the endpoint write was refused and not done.
- `delta.appendOnly` is a table property an owner can remove, not WORM storage.

## Table
| ID | Sev | Finding | Fix | Test | Status |
| --- | --- | --- | --- | --- | --- |
| H1 | High | Requester lost on the endpoint path; four-eyes void | App sends the signed-in user in `custom_inputs`; the agent refuses without a human identity; on the deployed path the endpoint writes nothing and the App records the request with `requested_by` from the proxy header (so a caller of the endpoint cannot pick the requester). All identity comparisons normalised (NFKC, invisible characters, case) | A: `test_endpoint_request_row_carries_the_signed_in_requester_and_they_cannot_approve`, `test_endpoint_refuses_when_identity_is_missing`, `test_requester_check_is_normalised`, `test_deferred_backend_writes_nothing_and_hands_the_row_to_the_app`, `test_app_records_the_request_with_the_header_identity`, `test_app_sends_requested_by_to_the_endpoint` | Fixed in code and deployed (endpoint v6, App). Residual: the live approve-own-request refusal and a full request-to-decision run were not executed against the deployed stack (see Live verification) |
| H2 | High | B5 approved plan edited on disk still runs | Not in F1 scope | none here | Open here, owned by the B5/lab fix pass |
| H3 | High | B5 single use not atomic | Not in F1 scope | none here | Open here, owned by the B5/lab fix pass |
| H4 | High | B5 approver identity case-sensitive, no allow-list | Not in F1 scope. The B2 equivalent is fixed (see H1, M5) | none here | Open for B5, owned by the B5/lab fix pass |
| M1 | Med | Model text rendered as Markdown | Every model-derived string is shown with `st.text` / `st.code` after `render.safe_text` (control and bidi characters removed, URL schemes defanged). Markdown-capable calls accept string literals only | S: `test_app_markdown_calls_take_only_string_literals`, `test_app_has_no_html_or_unsafe_flags`, `test_safe_text_defangs_links_images_and_controls` | Fixed. Not exercised in a browser (no render test of Streamlit itself) |
| M2 | Med | Approver sees 2 of the draft's fields | Full draft, every field, shown before the buttons; SHA-256 of the stored draft stored with the decision and checked inside the INSERT | S: `test_draft_fields_show_every_field_and_survive_garbage`; A: `test_signature_requires_reentered_identity_meaning_and_matching_hash` | Fixed |
| M3 | Med | Injection regex trivially bypassed | Not in F1 scope (eval fixer) | none here | Open here |
| M4 | Med | "Decision recorded" can be someone else's | Success only if a row with this decision's id exists; chain-head condition in the INSERT, bounded retry, loser gets 409 | A: `test_loser_of_a_race_is_told_it_lost`, `test_sql_store_matches_on_decision_id_not_on_request` | Fixed. A true concurrent-writer test against Delta was not run |
| M5 | Med | Allow-list mutable, unaudited, personal email | No address in code (setup script seeds placeholder role accounts `qa.approver.N@example.com`, real ones via `--approver`); `valid_from` / `valid_to`, checked in Python and in the INSERT; change data feed on; App has SELECT only | A: `test_revoked_or_not_yet_valid_approver_cannot_decide`, `test_sql_checks_validity_in_the_decision_insert`, `test_seed_is_placeholder_role_accounts_and_idempotent`, `test_no_personal_email_in_code_or_config`, `test_grants_agent_has_no_write_app_writes_requests_and_decisions_only` | Partly: `approvers` is not append-only (revocation is an UPDATE by an admin, visible in history and CDF); no IdP group sync |
| M6 | Med | B5 validator misses no-sample plans | Not in F1 scope | none here | Open here, B5 fix pass |
| M7 | Med | Sensitive data in traces and endpoint response | Not in F1 scope (the endpoint response now also carries `queue_row`, a copy of the draft that is stored anyway) | none | Open |
| M8 | Med | Supply chain | Not in F1 scope | none here | Open here |
| M9 | Med | Pickle trust at model load | Not in F1 scope | none here | Open here |
| L1 | Low | Hard-coded warehouse id, personal email, workspace paths | Removed from `app.py`, `app.yaml` (placeholder filled by `deploy_app.sh`), `backends.py` (env var required), `deploy_endpoint.py`, `04_build_kb.py`, `06_register_agent.py` and `databricks.yml` (bundle variable). The default experiment path in `06_register_agent.py` and `scripts/log_register_agent.py` still names a user folder | A: `test_no_personal_email_in_code_or_config` (approval code, App, build notebook) | Partly |
| L2 | Low | No rate limit on the LLM path | Not changed | none | Accepted risk for a demo (Free Edition quota is the cap) |
| L3, L4 | Low | B5 HMAC scope, audit log | Not in F1 scope | none | Open here |
| L5, L6 | Low | Citation guard scope, draft bound to request batch | Not in F1 scope | none | Open |
| L7 | Low | Documentation drift (threat model, governance) | ADR 0004, ADR 0009 and the runbook updated. `threat-model.md` and `data-governance.md` not touched in this pass | none | Partly |
| L8-L10 | Low | Snowflake role, B5 injection surface, gRPC | Not in F1 scope | none | Open here |

## Added by this pass (from the GxP review, same area)
| Item | Change | Test |
| --- | --- | --- |
| E-signature step | Re-entered identity, fixed meaning text per decision, reason, draft hash, UTC time stored | A: `test_signature_requires_reentered_identity_meaning_and_matching_hash`, `test_decide_cannot_be_called_without_the_signature_arguments` |
| Audit-trail tamper evidence | Hash chain over decisions, `verify_chain`, `scripts/verify_decision_chain.py`, Audit tab | A: `test_chain_is_intact_and_each_row_points_at_the_previous`, `test_chain_detects_edit_delete_reorder_and_fork`, `test_chain_hash_is_recomputable_from_text_timestamps` |
| Retention | `delta.logRetentionDuration` and `delta.deletedFileRetentionDuration` set to 3650 days on the audit tables, checked by `scripts/check_append_only.py` | A: `test_audit_tables_set_retention_explicitly`, `test_old_tables_are_migrated_by_adding_columns_only`, `test_ensure_table_runs_migration_and_properties` |

Tests were written together with the fixes against the new interfaces; most cannot run on the old code at all (the old `decide` had no signature arguments, the old endpoint path ignored `custom_inputs`). A before/after run of each was not done on a separate checkout.

## Live verification (Databricks Free Edition, 2026-12-09)
Done:
- Tables migrated in place (columns added, no row rewritten); history shows only CREATE, ADD COLUMNS, SET TBLPROPERTIES, WRITE; retention properties set; `check_append_only.py` clean; placeholder approvers seeded.
- Agent registered as model version 6 and the endpoint updated to it (`BRC_DEFER_QUEUE=1`).
- Endpoint called without identity: refused, nothing queued (HTTP 200 with a refusal body, 1 s).
- Endpoint called with identity: investigation ran. With the version-5 endpoint the model's `submit_for_approval` failed with `PERMISSION_DENIED ... INSERT on approval_requests` for the endpoint's automatic identity. This is what led to the "endpoint writes nothing, App records the request" design.
- App redeployed. HTTP: no credentials gives 302 to the workspace login; a bearer token gives 200 on `/`; `/_stcore/health` gives `ok`.
Not done:
- A request-to-decision run through the deployed App. Streamlit has no REST API, and the scripted live run (record a request as the signed-in user, try to approve it as the same user, decide a service-made request) was refused by the session's auto-mode safety classifier because it writes to the live approval tables. Nothing was written by that attempt. Run it by hand in the App UI, or with a script, if you want the evidence.
- Two-person approval (needs a second human identity).
