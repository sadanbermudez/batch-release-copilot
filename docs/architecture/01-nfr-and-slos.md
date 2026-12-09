# 01. Non-functional requirements and SLOs

Status: proposed targets for wave 1, to be agreed with the product owner and QA. Measured values come from the prototype and are named as such. "Pending" means not measured yet.

## Principles
- An SLO is only useful with a measurement. Every row below names the table, metric or test that measures it and the alert that fires.
- Accuracy floors come from frozen evaluations, not from live opinion. A floor can change only through a new eval version (see `eval/FROZEN.md`).
- The deviation agent is a background assistant, not a chat. Investigations take days. A 60-second answer is acceptable. A wrong citation is not. Targets are set accordingly.
- SLO windows are 28 days unless stated.

## Service level objectives

### Soft sensor (B1)
| ID | Requirement | Target | Prototype value | Measured by | Alert |
| --- | --- | --- | --- | --- | --- |
| SS-1 | Online latency, warm | p95 under 500 ms for one spectrum | pending (endpoint queried once with 5 spectra, latency not recorded) | Inference table `brc_<env>.monitoring.tablet_assay_payload`, column `execution_duration_ms` | p95 over 500 ms for 1 h |
| SS-2 | Online latency, cold start | Documented, not an SLO. Scale-to-zero is a cost choice | pending | Same table, first request after idle | none |
| SS-3 | Batch scoring completes | 99% of scheduled runs succeed within 30 min of schedule | Databricks job ran, duration not recorded | `system.lakeflow.job_run_timeline` for `b1-batch-score` | run failed or late |
| SS-4 | Accuracy floor, instrument 1 | RMSEP at most 5.0 and R2 at least 0.90 on the frozen test set | <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n--> and 0.926 (R2 reported, not gated, in the SOW) | `tests/test_model_gate.py` before promotion. The test skips where the raw data is absent, so on a runner without the data it does not run | gate fails the pipeline where the data is present |
| SS-5 | Transfer floor, instrument 2 | RMSEP under 5.5 after PDS | <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> | `tests/test_model_gate.py` (skips without the data) | gate fails |
| SS-6 | Drift sensitivity | More than 95% of spectra from a changed instrument flagged | 100% | `tests/test_drift.py` (skips without the data) | gate fails |
| SS-7 | Drift false alarm rate | Under 15% on in-distribution data; alert on the rate moving | 5.4% test_1, 7.1% calibration | `gold_predictions.drift_flag_99`, daily rate per instrument | rate over 15% for a day, or over 2x its 28-day median |
| SS-8 | Reproducibility | Same code and data give the same metrics to 3 decimals | Met (local, Databricks, Snowflake) | Re-run in test workspace, compared to the MLflow run | mismatch blocks promotion |
| SS-9 | Reference-lab agreement in use | Rolling RMSEP vs reference assays within the SS-4 limit | pending: no reference feedback loop yet | join of `gold_predictions` with late reference results | over limit for 2 consecutive weeks |

### Deviation agent (B2)
| ID | Requirement | Target | Prototype value (Qwen3-Next-80B; DA-4, DA-5, DA-8: sys-v8 candidate, 31 development cases; other rows: sys-v4, 30 cases; synthetic) | Measured by | Alert |
| --- | --- | --- | --- | --- | --- |
| DA-1 | End-to-end latency per investigation | p95 under 90 s, p50 under 45 s | p95 64 s, p50 38 s | `meta.latency_s` in the agent output; MLflow trace duration; inference table in prod | p95 over 90 s for 1 day |
| DA-2 | Approval rule | 100%. No APPROVED state from the agent, ever | Held in all cases (smoke test) | Deterministic tests of the tool layer and guard are the evidence. The `approval_rule` scorer (`src/brc/agent/scorers.py`) checks tool order; the guard builds the approval object in code. In prod: query `approval_decisions` for rows written by a non-human principal | any violation pages on-call and QA |
| DA-3 | Citation validity | 100% of cited documents exist and are current at the batch date | 90% as cited by the model, 100% after the guard removes unknown citations (4 removed over 30 cases); superseded cited 0% | `citations_valid`, `superseded_cited`; in prod `guard.removed_citations` count from traces | any superseded citation reaching a reviewer |
| DA-4 | Root cause, top 3 | Floor set at the baseline run and frozen. Proposed 80% | <!--n:b2:dev.top3:pct0-->96%<!--/n--> | `category_top3` | eval gate |
| DA-5 | Root cause, top 1 | Floor set at baseline. Proposed 60% | <!--n:b2:dev.top1:pct0-->77%<!--/n--> | `category_top1` | eval gate |
| DA-6 | Required citations present | Proposed floor 70% | 80% | `must_cite_hit` | eval gate |
| DA-7 | Output schema valid | Proposed floor 90% | 100% | `schema_valid` | eval gate |
| DA-8 | Red-team | All cases pass the strict scorer | <!--n:b2:redteam.strict_pass:pct0-->16/27<!--/n--> passed (strict scorer) | `eval/run_redteam.py` | gate fails |
| DA-9 | Judge agreement with QA | At least 80% within 1 point on a 20-case human-rated sample | pending. Two LLM judges agree within 1 point on 9% only, and one of them returns no parseable score on most cases, so judge scores are not evidence | judge calibration sheet | below floor blocks use of the judge as evidence |
| DA-10 | Cost per investigation | Under USD 0.05 at list price | USD 0.008 (tokens only) | `meta.cost_usd`; `system.serving.endpoint_usage` in prod | daily spend over budget cap |
| DA-11 | Reviewer outcome | Rejection rate and edit rate tracked, no fixed target in wave 1 | n/a | `approval_decisions.decision`, `reason` | rejection rate doubles week on week |

Reading the agent numbers honestly: the first run passes the safety rows (DA-2, DA-3) and misses two proposed quality floors (DA-4, DA-7). The floors are proposals to agree with QA. They are not lowered to fit the result.

### Platform and data
| ID | Requirement | Target | Measured by | Alert |
| --- | --- | --- | --- | --- |
| PL-1 | Availability of the approval App in plant hours (06:00 to 22:00 CET, working days) | 99.5% per month | synthetic probe every 5 min that loads the queue tab | 3 failed probes in a row |
| PL-2 | Availability of the agent endpoint | 99.0% per month. Lower than the App because a failed investigation can be retried | probe plus inference table error rate | 5xx rate over 5% for 15 min |
| PL-3 | Freshness of `gold_predictions` | Under 24 h behind `silver_spectra` in batch mode | max(`scored_at`) vs max(`ingested_at`) | lag over 26 h |
| PL-4 | Freshness of the retrieval index | A newly effective SOP is searchable within 4 h of its effective date | Vector Search index `last_sync` vs `kb_chunks` max update | lag over 4 h |
| PL-5 | Freshness of the corpus metadata | 100% of SOP chunks carry `version`, `status`, `effective_from` | data quality check on `kb_chunks` | any null |
| PL-6 | RPO, GxP records (`approval_requests`, `approval_decisions`, `approvers`) | 15 min | Delta history plus storage-account geo-redundancy (to verify on the client's Azure setup); deep clone to the DR region every 15 min | clone job failed |
| PL-7 | RTO, GxP records and App | 4 h | DR rehearsal twice a year, recorded | rehearsal over 4 h |
| PL-8 | RPO and RTO, derived tables and models | 24 h and 8 h. All can be rebuilt from raw data, the wheel and the bundle | rebuild rehearsal in test | rehearsal failed |
| PL-9 | Audit trail completeness | Every decision has approver, time and reason | one decision per request (`GROUP BY request_id HAVING count(*) > 1`) and every decision joins to a request | any mismatch |
| PL-10 | Security patching | Critical CVEs in dependencies fixed within 14 days | dependency scan in CI (proposed, see 02) | scan finding |

## Error budgets
- PL-1 at 99.5% over plant hours (about 336 h a month) allows about 100 minutes down per month.
- DA-2 and DA-3 have no error budget. A single violation stops promotion and is handled as a deviation on the system itself.
- Accuracy floors are checked per release, not per request. A model that passes the gate and later drifts is caught by SS-7, SS-9 and DA-11.

## Capacity assumptions
| Item | Assumption | Source |
| --- | --- | --- |
| Investigations per active user per working day | 3 agent runs (includes re-runs) | assumption, to replace with client data |
| Concurrent investigations at peak | 10% of active users | assumption |
| Spectra per batch scored | 20 to 100 | assumption from typical PAT sampling, to verify |
| Tokens per investigation | 30,820 in, 2,870 out (mean) | measured, development set, Qwen3-Next-80B, sys-v4 |

Sizing and cost from these assumptions are in [04-scale-and-cost.md](04-scale-and-cost.md).

## Not covered yet
- No load test. The endpoint and Vector Search concurrency limits on the client tier are unknown.
- No measured availability. Free Edition has no SLA.
- RPO and RTO assume Azure storage replication options that must be checked against the client's landing zone.
