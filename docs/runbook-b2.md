# Runbook: deviation agent (B2)

Short steps. All commands from the repo root. CLI profile is `brc`.

## Objects
- Model: `workspace.brc.deviation_agent`, alias `champion`.
- Vector Search: endpoint `brc-vs`, index `workspace.brc.kb_chunks_index` (source table `workspace.brc.kb_chunks`).
- Tables: `batch_records`, `gold_predictions`, `approval_requests`, `approval_decisions`, `approval_requests_eval` (eval writes only here).
- Jobs (bundle): `b2-build-kb`, `b2-eval`.
- App: `brc-deviation-console`.

## Deploy or redeploy
1. Build the wheel: `python -m pip wheel . --no-deps -w dist`. Copy it to `/Volumes/workspace/brc/raw/` with `databricks fs cp`.
2. Upload the corpus: `databricks fs cp -r data/synthetic dbfs:/Volumes/workspace/brc/raw/synthetic --overwrite`.
3. `databricks bundle deploy -p brc`, then `databricks bundle run b2_build_kb -p brc`. Wait for the index to be ONLINE.
4. Run the eval first: `python eval/run_eval.py --endpoint <llm>`. Compare with the recorded `eval/results/current.json` and the floors in `eval/gate.json`.
5. Register: `python scripts/log_register_agent.py --endpoint <llm>`. This logs a new version under the `challenger` alias. Only `scripts/promote.py` moves `champion`, and only if the gate passes.

## Roll back
1. List versions: `databricks model-versions list workspace.brc.deviation_agent -p brc`.
2. Point the alias at the previous version:
   `databricks registered-models set-alias workspace.brc.deviation_agent champion <previous_version> -p brc`
   (or `MlflowClient().set_registered_model_alias`).
3. If a serving endpoint exists, update it to the same version. If only the App is used, restart the App.
4. Note the reason in the change log. Rolling back does not touch the approval queue.

## Re-run the eval
- Full, with judge: `python eval/run_eval.py --endpoint <llm> --tag <name>`. Takes about 10 to 25 minutes depending on the model.
- Red team: `python eval/run_redteam.py --endpoint <llm>`.
- Gate in CI: `pytest -m evalgate` (live) and plain `pytest` (frozen files and recorded baseline).
- Check the frozen files: `python eval/freeze.py --check`. If they differ, do not edit them. Create eval version 2.

## Rotate access
- The CLI uses OAuth (browser login). To rotate: `databricks auth login -p brc`. No token is stored in the repo.
- The App runs as its own service principal. To rotate, delete and recreate the App, then re-grant the table privileges listed below.
- Grants the App principal needs: SELECT on `batch_records`, `gold_predictions`, `kb_chunks`; SELECT and MODIFY on `approval_requests` and `approval_decisions`; CAN USE on the SQL warehouse.
- Production note: the agent (serving endpoint) writes nothing; the App records requests (requested_by = signed-in user) and decisions. Free Edition has one user and the endpoint's automatic identity cannot be named in a GRANT, so two-person separation is not demonstrated. Apply the grants with `python scripts/setup_approvals.py --grants --app-principal <app service principal client id> --agent-principal <name>`.

## Incident steps
1. **Wrong or unsafe answer.** Take a screenshot or copy the request id. Open the trace in the MLflow experiment `b2-deviation-agent` (search by time). Reject the pending request in the App with a reason. Roll back the alias if the cause is the new version.
2. **Suspected prompt injection.** The answer shows a red notice and `guard.injection_flags`. Find the source document in the trace. Fix or remove the text in the source record. Add a red-team case to `eval/redteam` in a new eval version.
3. **Something was approved that should not have been.** Only a person can do this. Read `approval_decisions` for approver, time, reason. Open a deviation on the approval process itself.
4. **Cost or quota alert.** Stop the App (`databricks apps stop`). Scale the serving endpoint to zero. Check `b2-eval` is not looping. Free Edition disables compute when the quota is passed.
5. **Index stale or empty.** Run `b2-build-kb`. Check `indexed_row_count` (107 rows expected for the demo corpus).
6. **LLM endpoint rate limited.** The client retries 4 times with backoff. If it persists, switch `BRC_LLM_ENDPOINT` to the second choice in ADR 0003 and re-run the eval before promoting.


## Updated 2026-12-09
- Tables: `approval_requests`, `approval_decisions` (append-only), `approvers`, view `approval_status_v`. Verify with `python scripts/check_append_only.py`.
- Register: run bundle job `b2-register-agent` (logs on Linux). Then `python scripts/deploy_endpoint.py <version>`.
- Rollback: set alias `champion` to the previous version and run `deploy_endpoint.py <that version>`.
- Stop the App when not in use: `databricks apps stop brc-deviation-console`.

## Updated 2026-12-10 (security fix pass F1)
- Set `BRC_WAREHOUSE_ID` (SQL warehouse id) in your shell for every script, and `BUNDLE_VAR_warehouse_id` for bundle jobs. No id is stored in the repo; `scripts/deploy_app.sh` writes it into `app.yaml` at deploy time.
- Set up or migrate the approval tables, retention properties and placeholder approvers: `python scripts/setup_approvals.py` (adds columns only; never rewrites rows). Real approvers: `--approver name@client.com` (not in code). Revoke: `--revoke name@client.com`.
- Verify: `python scripts/check_append_only.py` (appendOnly, history, retention) and `python scripts/verify_decision_chain.py [--expect-head <hash>]`. Run both on a schedule and store the head hash outside the table owner's reach.
- Endpoint: `python scripts/deploy_endpoint.py <version>` sets `BRC_DEFER_QUEUE=1`, so the endpoint writes nothing and the App records the request.
- Deploy the App with `MSYS_NO_PATHCONV=1 bash scripts/deploy_app.sh` on Git Bash. The App auto-stops after 24 h; stop it with `databricks apps stop brc-deviation-console`.
- Periodic audit-trail review (suggested monthly): chain verification, duplicate decisions per request, decisions by users not in `approvers` at that time, `SET TBLPROPERTIES` events in the history of the three approval tables, and changes to `approvers`.

## Updated 2026-12-09 (fix pass F5)
- Pending requests with no human requester (made before the identity fix) are listed and voided, append-only, by `python scripts/void_legacy_requests.py [--dry-run]`; then run `python scripts/verify_decision_chain.py`. The App never offers a decision for such a request.
- The person who runs an investigation starts the approval request with the "Request QA approval" button; one request per draft hash.
