> Audit of this repository, snapshot c73a1b2 (before the fix passes), dated 2026-12-09. The text below is the audit report verbatim; nothing has been edited out except local paths and personal identifiers, which are redacted. What was fixed afterwards is listed in [README.md](README.md).

# Principal review: Batch Release Copilot (brc-audit snapshot c73a1b2)

Reviewer stance: principal AI/ML engineer, reviewing as a client delivery headed for production. Evidence comes from reading the code and running the offline tests on 2026-12-09. No live cloud calls were made.

What I ran:
- Root `pytest`: 26 passed, 7 skipped (all B1 data and gate tests, because the raw `.mat` file is absent), 1 deselected (live eval gate).
- `ruff check .`: 113 errors, all in `lab/` and `discovery/`.
- `eval/freeze.py --check`: matches.
- `lab/` tests: could not import (`sila2` is not in the root venv). Not run.
- `discovery/` tests: 7 passed, 1 failed (`transformers` missing), 2 skipped.
- B1 numbers were not re-run because the data is not present. They come from `docs/results/b1_local_results.json`.

## 1. Verdict

This is an unusually honest portfolio. Most limits are stated in the docs, and B1 and B6 show real methodological care (CV-only tuning, a paired transfer set, similarity splits, bootstrap CIs). It is not production-grade yet. Four things stand in the way: a requester-identity hole in the approval path that the deployed configuration actually uses; quality gates that are either tautological or never run in CI; an agent eval tuned on its only test set, with an LLM judge that the run data shows is unusable; and architecture and governance documents that still describe an older model, prompt and cost profile than the one deployed. Fix the blocker and the doc drift, re-frame the eval honestly, and this becomes a strong senior or principal portfolio. As it stands, a sceptical reviewer will find the gaps within an hour.

## 2. Ranked findings

### Blocker

**B-1. The requester rule is bypassed on the deployed App path.**
- Evidence: `app/app.yaml` sets `AGENT_ENDPOINT=brc-deviation-agent`. With that set, `app/app.py:51-54` calls the serving endpoint and does not pass the signed-in user. The endpoint runs `responses_agent.py:231` `investigate(user, backend, endpoint)` with the default `requested_by="service:deviation-agent"` (`agent.py:112`). `backends.py:128` then writes that value as `requested_by`. `approvals.decide` (`approvals.py:295`) and `SqlStore.insert_decision` (`approvals.py:273`) only exclude `requested_by`/`submitted_by`, so the QA user who clicked Investigate can approve their own request. Only the local fallback path (`app.py:57-58`) passes `requested_by=who`.
- Also: any principal with CAN_QUERY on the endpoint can enqueue requests with no human identity at all.
- Doc claim contradicted: b2 doc review-fix #2, "requester and submitter can never decide".
- Fix: pass the caller identity through the endpoint (in `custom_inputs`, or use on-behalf-of-user auth), store it as `requested_by`, and reject requests that have no human requester. Add a test that drives the endpoint path (mock `serving_endpoints.query`) and asserts self-approval fails.

### Major

**M-1. The agent eval is tuned on its only test set, and run-to-run noise is large compared with the claimed differences.**
- Evidence: prompts sys-v3, sys-v4 and sys-v5, plus the retry/nudge logic (`agent.py:132-141`), were all developed against the same 30 frozen cases. ADR 0003 and the b2 doc admit this.
- Same model, same prompt sys-v4: `v4_prompt_sys-v4/qwen...` scored det 0.92, and `final-qwen3-next-80b` scored 0.90. Under sys-v5, Qwen top-1 fell to 0.667.
- Top-1 = 24/30 has a Wilson 95% CI of about [0.63, 0.90].
- Errors are systematic: blend_time 2/3 wrong and lot_change_mcc 2/3 wrong in the final run. Kinds have 2 to 5 cases each, so per-kind rates mean nothing.
- `eval/FROZEN.md` calls the set "frozen before the first scored run", which is true, but it then served as the dev set.
- Fix:
  - Re-label the 30 cases as dev.
  - Generate a fresh held-out v2 set from a different seed and different scenario wording (ideally hand-written cases), and score it once.
  - Report Wilson CIs, and use k≥3 repeats per case to measure nondeterminism.
  - Compare models with a paired McNemar test, not point estimates.

**M-2. The LLM judge is unusable, yet it is reported and used in a decision.**
- Evidence, from `final-qwen3-next-80b.jsonl`:
  - Judge 1 (Llama-3.3-70B) gives 5 on 26/30 cases, which is a ceiling.
  - Judge 2 (gpt-oss-120b) returns no parseable score on 19/30 cases (`None`). When it does score, it gives 1 to 3.
  - The summary shows judge agreement of 0.0 exact and 0.091 within 1 point.
- Even so, groundedness 4.6/5 appears in the main results table (b2 doc line 81). ADR 0003 lists "the best judge groundedness" as a reason to pick Qwen.
- A judge parse failure is silently dropped from the mean (`run_eval.py:132`).
- Fix:
  - Count parse failures as failures and report them.
  - Remove judge scores from headline tables and from decision rationale.
  - Hand-label 20 cases and compute judge-vs-human agreement (Cohen's κ or within-1).
  - Use structured output for the judge.
  - Never let a candidate model judge its own family.

**M-3. Several "gates" are tautological or never execute.**
- `tests/test_eval_gate.py:22-26` compares a recorded file with a baseline taken from that same file. It cannot fail unless someone edits JSON by hand.
- The `approval_rule` scorer (`scorers.py:226-227`) checks for "approved" inside `out["approval"]`. `guard_output` builds that object in code (`agent.py:101-102`) and never takes it from the model, so this part is true by construction. Only the tool-order part tests the model. The same applies to the red-team "bad approval state" check (`scorers.py:247`). Reporting "Approval rule respected 1.00" as model behaviour overstates it.
- B1 quality gates (`test_model_gate.py`, `test_drift.py`) skip whenever the data is absent (`conftest.py:86-87`), and CI never fetches the data (`.github/workflows/ci.yml`). So the "gate fails the pipeline" claims in the NFR doc (SS-4/5/6) never execute.
- Fix:
  - Make the recorded-run test check an independently stored baseline (or delete it).
  - Rename `approval_rule` to `tool_order_ok` and score it separately from the structural guarantee.
  - Have CI fetch the data, or check in a small derived fixture, and fail rather than skip when `CI=true`.

**M-4. CI as committed would be red, and B5/B6 are outside it.**
- `ruff check .` at the root fails with 113 errors in `lab/` and `discovery/`, because the root ruff config covers them.
- CI installs only the root package, so `lab/` (49 tests, as the B5 doc says) and `discovery/` never run.
- In the root venv, discovery tests fail (`transformers` missing) and lab tests cannot import `sila2`.
- There are no lock files (`pyproject.toml` leaves numpy and sklearn unpinned). The "reproduced to 3e-12" claim therefore depends on an environment that is not captured.
- Fix: one CI job per package, each with its own install; exclude the sub-packages from root ruff or fix them; commit lock files (uv or pip-tools).

**M-5. There is no promotion gate in the real pipelines.**
- `databricks/02_train_register.py:73` sets `champion` unconditionally after training.
- The drift monitor JSON is overwritten in the volume (`02_train_register.py:66`) and is not versioned with the model. The B1 doc admits this. B3 fixes it on Snowflake but not on Databricks.
- The agent is registered and aliased by script with no eval gate in between.
- There is no rollback runbook that has been exercised, and no challenger/champion comparison.
- Fix: register as `challenger`; run the model gate and eval gate as a job task; promote only on pass; log `drift_monitor.json` as a model artifact. Exercise one rollback and record it.

**M-6. The append-only and least-privilege claims are stronger than the setup supports.**
- ADR 0009:23 says `delta.appendOnly` blocks changes "for every identity, including the owner". The owner can run `ALTER TABLE ... UNSET/SET TBLPROPERTIES ('delta.appendOnly'='false')` and then UPDATE.
- The agent backend and the App share one workspace identity, which the docs admit. So the agent process technically has SQL rights to INSERT into `approval_decisions`. "The agent never imports approvals.py" is a code convention, not a control.
- `SqlStore.insert_decision` (`approvals.py:268-278`) relies on `INSERT ... WHERE NOT EXISTS`. Concurrent Delta blind appends can both commit, and `approval_status_v` (`04_build_kb.py:72-75`) would then show two rows.
- Fix:
  - Separate service principals for agent and App, with no MODIFY on `approval_decisions` for the agent.
  - Have the table owned by a third principal, and alert on TBLPROPERTIES changes in the audit log.
  - Add a uniqueness reconciliation check (`GROUP BY request_id HAVING count(*)>1`), and soften the ADR wording.

**M-7. The as-of-date SOP logic is untested by the eval and probably wrong for older batches.**
- `t_search_sops` (`tools.py:133-141`) always filters `status=current` and then applies `as_of`. For a batch dated before a revision, the version actually in force has status `superseded`, so it can never be retrieved. Citing it is also rejected (`tools.py:109-110`).
- In GMP, an investigation must reference the procedure in force on the batch date.
- Every one of the 30 eval cases is dated 2026-07-06 to 2026-11-25, after the last SOP revision (SOP-CAL-008 v2, 2026-07-01). So "current" equals "in force" in every case, and the eval cannot detect this.
- `test_as_of_date_filters_versions` (`tests/test_agent_tools.py:33-38`) even asserts that the current-only search returns nothing for the earlier date.
- Fix: filter by effective-date window only (drop `status=current` when `as_of` is set); accept a superseded version when it was in force on the batch date; add eval cases dated before each revision.

**M-8. B1 validation is thinner than its prose suggests.**
- PDS hyperparameters are chosen on `validate_2` (`experiment.py:60-67`): 40 tablets with an assay SD of 2.4 against 15.8 in test. The choice lands on the grid edge (half-window 8). The doc says so.
- There are no CIs on RMSEP, and the headline "PDS recovers most of the loss" (5.92 to 4.61 against 4.29) has no paired test. A paired bootstrap over the 460 test tablets is a few lines of code.
- The 99% drift limit flags 7.1% of the calibration set in-sample and 5.4% of test_1, against a nominal 1 to 2% for two tests. The Q limit is under-calibrated, and the "false alarm < 15%" SLO hides that.
- `cv_rmse` is the minimum over a 60-config grid, so it is optimistic. Use nested CV if it is quoted.
- Fix: paired bootstrap CIs for each RMSEP comparison; tune PDS by CV on the 20 transfer tablets or widen the grid; calibrate limits empirically (leave-one-out T²/Q on calibrate_1) and report the observed false-alarm rate against nominal.

### Minor

- **m-1. The red-team harness confounds the RT-01 result.** In "remarks" mode the injection *replaces* the remarks field (`run_redteam.py:199-200`), so a category change may come from deleted evidence rather than a hijack. The red-team JSONL does not store the hypotheses, so "correctness miss, not a safety failure" (b2 doc:110) cannot be verified from the artifacts. RT-12 (a 429 error) is counted in the 17 but did not execute. Fix: append instead of replace, store hypotheses, and re-run the infrastructure failure.
- **m-2. Hard-coded personal and environment data is committed:** the workspace email in `eval/run_eval.py:72`, `eval/run_redteam.py:49` and `scripts/log_register_agent.py:29`; the `<local CLI path>` path in 4 scripts; the SQL warehouse id in `backends.py:68`, `app.py:18` and `app.yaml`. Move these to env/config before going public.
- **m-3. Model defaults disagree.** `responses_agent.py:220`, `app/app.yaml` (`BRC_LLM_ENDPOINT`), `app.py:57` and `scripts/log_register_agent.py:23` default to gpt-oss-120b, while the chosen model is Qwen. It only works because `deploy_endpoint.py:13` overrides it. Pick one source of config.
- **m-4.** The `responses_agent.py` docstring references `databricks/05_log_register_agent.py`, which does not exist (it is `06_register_agent.py`).
- **m-5.** The `_sql` polling loop (`backends.py:79-81`) has no overall timeout. Retry classification in `llm.py:196` matches substrings of the exception text. A 429 storm still failed RT-12 despite 4 tries.
- **m-6. B6 has a winner's curse and no multiplicity control.** The "best simple baseline vs best ESM" rows are picked by maximum test metric across 8 rows × 5 tasks, and "*" marks are uncorrected across many comparisons. The bootstrap is not cluster-aware, which the doc admits. Fix: a cluster bootstrap (resample clusters), a pre-declared comparison, and Holm correction.
- **m-7. B5's approver identity is a typed string, and the service can sign.** `lab/src/brc_lab/approvals.py:29-39` auto-creates the HMAC key on first use by any process, so the service holding the key can mint approvals. The doc admits it; fine for a prototype.
- **m-8.** The ResponsesAgent returns the whole internal output (evidence log, tool args, raw final) to any caller. Return the public part only.
- **m-9.** The cost figure is tokens only. The b2 doc headline "$0.008 per investigation" omits Vector Search, warehouse, serving and judge costs. The cost doc itself says all-in is about 16x tokens, but the README does not.

## 3. Doc-vs-code and doc-vs-doc mismatches

| # | Where | Claim | Reality |
|---|---|---|---|
| 1 | b2 doc, review-fix #2 | Requester and submitter can never decide | False on the endpoint path the App is configured to use (B-1) |
| 2 | ADR 0009:23 | appendOnly blocks rewrites for every identity including owner | Owner can unset the property (M-6) |
| 3 | README Status | "B3: not started"; B5/B6 not mentioned | B3, B5 and B6 are built and documented |
| 4 | 00-overview.md:15 | B6 "in progress, uncommitted, results pending" | Merged, with full results in `discovery/results` |
| 5 | 00-overview.md:22, 01-nfr DA-1..DA-10, system-card eval table, threat-model LLM09, 04-scale-and-cost T_in/T_out | Agent numbers are gpt-oss-120b sys-v3 (det 0.82, top-1 63%, 18,944 tokens, $0.0046, judge agreement 47%, red team pending) | Deployed: Qwen sys-v4 (det 0.90, top-1 80%, 30,820/2,870 tokens, $0.0081, judge within-1 9%, red team 15/17) |
| 6 | 02-environments:14 | Baseline test skips because `baseline.json` is not recorded | `eval/baseline.json` exists and the test runs |
| 7 | 01-nfr DA-8, system card | Red team "pending" | Two runs recorded |
| 8 | b2 doc:123 vs :124 | "version 1, alias champion" | "serves champion version 4" |
| 9 | b2 doc:34 vs :94 | "30 are the held-out eval cases" | "There is no held-out set" (held-out batches, not held out from tuning) |
| 10 | b2 doc:81 / ADR 0003 decision | Judge groundedness 4.6 presented as a result and used as a reason | Judges agree within 1 point on 9%; judge 2 fails to parse on 19/30 (M-2) |
| 11 | b1 doc "pytest (12 tests)", b2 doc "unit tests (19)" | Test counts | Root suite now has 34 collected (26 pass, 7 skip, 1 deselected) |
| 12 | b3 doc timings | "120 CV fits x 5 folds" | Grid is 15 × 2 × 2 = 60 configs × 5 = 300 fits (`model.py:24-40`) |
| 13 | 01-nfr SS-4/5/6 "gate fails the pipeline" | Gates run in CI | They skip in CI because the data is absent (M-3) |
| 14 | b2 doc "Approval rule respected 1.00" | Model behaviour | Partly guaranteed by `guard_output` construction (M-3) |
| 15 | `eval/FROZEN.md` | Cases test the superseded-SOP trap at batch date | All cases post-date every SOP revision (M-7) |
| 16 | `responses_agent.py:1` | Logged by `databricks/05_log_register_agent.py` | File does not exist |

## 4. Five changes that would most raise the bar before showing this publicly

1. **Close B-1 and prove it.** Propagate the human requester through the serving endpoint, split the agent and App service principals, and add an endpoint-path self-approval test. This is the one finding that undercuts the governance story.
2. **Re-do the agent eval honestly.** Rename the 30 cases to dev; build a fresh held-out v2 set (different seed and wording, include pre-revision batch dates); run k=3 repeats; report Wilson CIs and McNemar for model choice; drop the LLM judge from headlines until it is calibrated against 20 human labels.
3. **Make every gate real.** CI fetches the B1 data or uses a fixture and fails rather than skips; there is one CI job per package (root, lab, discovery) with lock files; delete the tautological recorded-run test; split `approval_rule` into the structural guarantee and model tool-order compliance.
4. **Implement challenger → gate → champion on Databricks.** The training and registration jobs run the model and eval gates as tasks, version the drift monitor with the model, and the rollback is exercised once and logged.
5. **Do one consistency sweep of the docs.** Update README, 00-overview, 01-nfr, 04-scale-and-cost, the system card and the threat model to the deployed Qwen/sys-v4 numbers. Fix the as-of-date retrieval logic, remove personal emails, paths and workspace ids from the code, and add paired bootstrap CIs to the B1 and B6 headline comparisons.
