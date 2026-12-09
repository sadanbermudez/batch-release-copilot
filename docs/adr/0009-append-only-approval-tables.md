# ADR 0009: Append-only approval tables with a derived status

Status: accepted, 2026-12-09. Supersedes the single `approval_queue` table in ADR 0004.

## Context
The first version used one table, `approval_queue`, with a `status` column. The agent inserted PENDING rows. The App ran `UPDATE` to approve or reject and wrote a second table, `approval_audit`. An architecture review found three weaknesses:
- The App's service identity could `UPDATE` and `DELETE` the audit table. An audit trail that its writer can edit is not an audit trail.
- Unity Catalog has no INSERT-only grant. `MODIFY` covers insert, update, delete and merge together.
- The App fell back to a default user name when the identity header was missing, and any signed-in user could approve.

## Decision
Two tables, each with one writer and one kind of write.

| Table | Written by | Operation | Content |
| --- | --- | --- | --- |
| `approval_requests` | App (records the request the agent prepared) | INSERT only | request id, batch, draft, `requested_by` (the signed-in user from the proxy header), `submitted_by` (`service:deviation-agent`), time |
| `approval_decisions` | App | INSERT only | decision id, request id, APPROVED or REJECTED, approver, reason, signature meaning, SHA-256 of the draft shown, UTC time, `seq`, `prev_hash`, `row_hash` |
| `approvers` | admin (setup script) | INSERT, and UPDATE of `valid_to` to revoke | allow-list with `valid_from` / `valid_to`; seeded with placeholder role accounts, never a personal address |

Update 2026-12-10 (security fix pass F1): the serving endpoint no longer writes anything. Its automatic identity cannot insert into `approval_requests` on Free Edition, and it should not: the endpoint returns the prepared request, and the App writes it with `requested_by` taken from the proxy header. A caller of the endpoint therefore cannot choose who the requester is, and the requester-cannot-approve rule holds on the deployed path. The App passes the signed-in user to the endpoint only so the audit trail of the run shows it.

The current status is not stored. The view `approval_status_v` joins requests to decisions: no decision row means PENDING.

How "never update, never delete" is enforced, since a grant cannot do it:
1. **`delta.appendOnly = true`** on both tables. Delta rejects UPDATE, DELETE and MERGE on them, for every identity that writes through Delta. **This is a table property, not WORM storage.** The owner can unset it and then rewrite; DROP TABLE, `CREATE OR REPLACE TABLE`, and deletion of the underlying files are separate paths that this property does not stop. Whether TRUNCATE, RESTORE and `CREATE OR REPLACE` are refused on an append-only table was not tested here; do not rely on it. The control is therefore "detect and deter", with the compensating controls in points 3 and 5.
2. **No UPDATE or DELETE statement exists** in the agent or App code. A unit test scans the SQL the decision path issues.
3. **Delta change data feed on** and **`DESCRIBE HISTORY` check**. The build job and `scripts/check_append_only.py` read the history of both tables and fail if any operation other than CREATE, SET TBLPROPERTIES or WRITE appears (`tables.check_history`). This is the evidence that nothing was rewritten.
4. **Retention is set explicitly.** Delta keeps the transaction log (what `DESCRIBE HISTORY` reads) for `delta.logRetentionDuration`, default 30 days, and keeps removed data files for `delta.deletedFileRetentionDuration`, default 7 days. With the defaults the evidence of a `SET TBLPROPERTIES` or a rewrite disappears after a month, and `VACUUM` may delete old files after a week. Both are set to `interval 3650 days` (a stand-in for the client's record-retention period) in `tables.APPEND_ONLY_PROPS`, applied by `scripts/setup_approvals.py` and checked by `scripts/check_append_only.py`. These are properties too: the owner can shorten them. Alert on any `SET TBLPROPERTIES` in the history.
5. **Hash chain over decisions.** Every decision row stores `seq`, `prev_hash` and `row_hash = SHA-256(prev_hash, seq, decision id, request id, decision, approver, reason, meaning, draft hash, decided_at)`. `brc.agent.approvals.verify_chain` (and `scripts/verify_decision_chain.py`, and the Audit tab of the App) recomputes it. An edited field, a deleted or inserted middle row, a reordered row and a fork are detected. A deleted tail is not detected by the chain alone: record the head hash somewhere the table owner cannot edit (a ticket, the QMS) and pass it as `--expect-head`. The INSERT itself only succeeds if the chain head it saw is still the head, so two concurrent decisions cannot both extend the same row; the loser retries. Decisions written before the chain existed have no `seq` and are reported as "legacy rows".
6. **One decision per request.** The decision INSERT is `INSERT ... SELECT ... WHERE NOT EXISTS (existing decision)`. A second click inserts nothing and the App shows a 409.

Server-side rules, checked in Python for clear errors and repeated inside the INSERT so a bug in the layer above cannot skip them:
- Identity comes only from the `X-Forwarded-Email` header set by the Apps proxy, normalised (NFKC, invisible characters removed, trimmed, case-folded) on both sides of every comparison. Missing or malformed header: refuse with 401. There is no default user.
- The approver must be in `approvers` and inside `valid_from` .. `valid_to` at the moment of the decision (checked in Python and inside the INSERT). Revoking is setting `valid_to`.
- The approver must not be `requested_by` or `submitted_by` of the request. The requester can never approve their own request. The agent identity is never on the allow-list.
- Signature step: the approver sees the full draft, re-enters their e-mail, and confirms the fixed meaning text for the decision ("Reviewed and approved for submission to QMS" / "Reviewed and rejected: not for submission to QMS"), with a reason. The row stores the meaning and the SHA-256 of the exact stored draft text; the INSERT checks that hash against the stored draft.
- A decision counts as recorded only if a row with this decision's own id exists afterwards. If another approver decided first, the second gets a 409, not a success message.

What this record is: acceptance of an AI draft by a named, authorised reviewer. The client QMS (for example Veeva) holds the deviation record and the GMP record of truth, and applies the legally binding electronic signature. This app prepares that record. It is not a validated 21 CFR Part 11 signature system.

## Alternatives
- Row-level permissions on one table: Unity Catalog cannot say "insert but not update" per table.
- Event table plus status column maintained by trigger: needs UPDATE, same problem.
- External ledger or signed log: stronger, out of scope for Free Edition.

## Limits
- The table owner can still `ALTER TABLE ... SET TBLPROPERTIES (delta.appendOnly = false)` and then rewrite. Appending is enforced against the writers, not against an admin who changes the property. The history check would show `SET TBLPROPERTIES` followed by `UPDATE`. In production, restrict ownership to a platform group and alert on property changes.
- Free Edition has one human user and cannot create a second identity, so separate identities (agent writes requests, App writes decisions, approver is a different person from the requester) are designed and tested but not demonstrated with two people. Unity Catalog grants for the App principal are set (`setup_approvals.grant_statements`). The serving endpoint runs as an automatic identity that cannot be named in a GRANT, so its read-only status is by design (it never writes) rather than by grant. A requester who is also the only approver can decide only requests made by someone else, for example `service:deviation-agent` from the command line.
- "One decision per request" depends on the NOT EXISTS check plus the chain-head condition. Delta has no enforced unique constraint; the chain verification and a periodic duplicate query (`GROUP BY request_id HAVING count(*) > 1`) catch a violation after the fact.
- The `approvers` table is not append-only (revocation is an UPDATE of `valid_to` by an admin). Its changes are visible in Delta history and the change data feed; review them in the periodic audit-trail review.

## Consequences
Rejecting and re-deciding is not possible. A wrong decision is corrected by a new request and a new decision, which keeps both on record. The Part 11 signature on the deviation record is made in the QMS; this decision records acceptance of the AI draft only.
