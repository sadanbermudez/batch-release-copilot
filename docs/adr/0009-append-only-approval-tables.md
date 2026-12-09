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
| `approval_requests` | agent identity | INSERT only | request id, batch, draft, `requested_by`, `submitted_by`, time |
| `approval_decisions` | App identity | INSERT only | decision id, request id, APPROVED or REJECTED, approver, reason, time |
| `approvers` | admin | INSERT | allow-list of emails that may decide |

The current status is not stored. The view `approval_status_v` joins requests to decisions: no decision row means PENDING.

How "never update, never delete" is enforced, since a grant cannot do it:
1. **`delta.appendOnly = true`** on both tables. Delta rejects UPDATE, DELETE and MERGE on them, for every identity, including the owner. This is a table property, not a convention.
2. **No UPDATE or DELETE statement exists** in the agent or App code. A unit test scans the SQL the decision path issues.
3. **Delta change data feed on** and **`DESCRIBE HISTORY` check**. The build job and `scripts/check_append_only.py` read the history of both tables and fail if any operation other than CREATE, SET TBLPROPERTIES or WRITE appears (`tables.check_history`). This is the evidence that nothing was rewritten.
4. **One decision per request.** The decision INSERT is `INSERT ... SELECT ... WHERE NOT EXISTS (existing decision)`. A second click inserts nothing and the App shows a 409.

Server-side rules, checked in Python for clear errors and repeated inside the INSERT so a bug in the layer above cannot skip them:
- Identity comes only from the `X-Forwarded-Email` header set by the Apps proxy. Missing or malformed header: refuse with 401. There is no default user.
- The approver must be in `approvers`.
- The approver must not be `requested_by` or `submitted_by` of the request. The requester can never approve their own request. The agent identity is never on the allow-list.

## Alternatives
- Row-level permissions on one table: Unity Catalog cannot say "insert but not update" per table.
- Event table plus status column maintained by trigger: needs UPDATE, same problem.
- External ledger or signed log: stronger, out of scope for Free Edition.

## Limits
- The table owner can still `ALTER TABLE ... SET TBLPROPERTIES (delta.appendOnly = false)` and then rewrite. Appending is enforced against the writers, not against an admin who changes the property. The history check would show `SET TBLPROPERTIES` followed by `UPDATE`. In production, restrict ownership to a platform group and alert on property changes.
- Free Edition has one user. The demo allow-list holds that one email. Requests made through the App by that user cannot be decided by that same user. Requests made by the agent from the command line (`requested_by = service:deviation-agent`) can.
- "One decision per request" depends on the NOT EXISTS check. Two clicks at the same instant could both pass it. A unique key would close this. Delta has no enforced unique constraint, so the history check and a periodic duplicate query (`GROUP BY request_id HAVING count(*) > 1`) cover it.

## Consequences
Rejecting and re-deciding is not possible. A wrong decision is corrected by a new request and a new decision, which keeps both on record.
