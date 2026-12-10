# 03. Observability

Status: design, with the parts that exist in code marked. The prototype has MLflow tracing in the agent and drift statistics in `gold_predictions`. Inference tables, monitors, dashboards and alert routing are target design.

## What we need to see, and why
| Question | Who asks | Signal |
| --- | --- | --- |
| Is the soft sensor still looking at familiar spectra? | PAT lead | T2 and Q flag rate per instrument per day |
| Is it still accurate? | PAT lead, QA | rolling RMSEP against late reference assays |
| Did the agent cite something wrong or superseded? | QA | guard counters per trace, reviewer rejections |
| Did anything bypass the approval gate? | QA, security | inserts into `approval_decisions` by any principal not on `approvers`; `SET TBLPROPERTIES` events in `DESCRIBE HISTORY` |
| Is it fast and up? | run team | latency and error rate per endpoint |
| What does an answer cost? | product owner | tokens and USD per investigation, platform spend per day |

## Signals and where they live
| Signal | Source | Exists today | Target location |
| --- | --- | --- | --- |
| Soft sensor predictions, T2, Q, flags, model version | `databricks/03_batch_score.py` writes `gold_predictions` | yes (batch) | same, plus endpoint inference table |
| Endpoint requests and responses | Model Serving inference tables (AI Gateway) | no | `brc_<env>.monitoring.<endpoint>_payload` |
| Agent traces: one AGENT span, one TOOL span per tool call, one CHAT_MODEL span per LLM call with token usage | `mlflow.start_span` in `src/brc/agent/agent.py`, `tools.py`, `llm.py` | yes | MLflow experiment per environment; trace tables in UC when served |
| Agent guard outcomes: removed citations, raw citations, injection flags, schema_ok, tool call list | `guard_output()` in `agent.py`, returned in `out["guard"]` | yes, in the response | parsed into `monitoring.agent_guard_events` by a small job |
| Latency, tokens, cost per investigation | `out["meta"]` (`latency_s`, `llm_seconds`, `input_tokens`, `output_tokens`, `cost_usd`) | yes | same, plus `system.serving.endpoint_usage` for billed tokens |
| Eval results | `eval/results/*.summary.json`, `databricks/05_run_eval.py` appends to `eval_results` | yes | `monitoring.eval_results`, one row per case per run |
| Approval decisions | `approval_requests`, `approval_decisions` (`app/app.py`) | yes | same |
| Platform spend | `system.billing.usage` (Databricks), `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` (Snowflake, used in B3a) | Snowflake yes, Databricks Free Edition has no per-run figure | daily cost table |
| Job health | `system.lakeflow.job_run_timeline` | available on paid tiers | alert source |

Prompt version and endpoint name are on every trace (`investigate` span inputs). That makes "which version said this" answerable for any output a reviewer questions.

## Drift monitoring
### Soft sensor (input drift, label-free)
- Per spectrum: T2, Q and `drift_flag_99` (ADR 0002).
- Monitored quantity: daily flag rate per instrument, not single flags. Calibration data itself flags about 7% at 99% because the limits are approximate on 155 samples (B1).
- Rules:
  - Warning: daily rate over 15%, or over 2 times the 28-day median.
  - Critical: Q flag rate over 50% on any instrument in a day. The instrument-change event in B1 gave 100%.
- Action on critical: the PAT lead checks for an instrument or material change, and the transfer procedure (PDS with paired tablets) is started if the cause is an instrument. A flag means "look", not "wrong" (B1: error rose 38% while flags rose to 100%).
- Target implementation: a Lakehouse Monitoring (data quality monitoring) profile on `gold_predictions`, sliced by `instrument`, plus a scheduled SQL alert on the rate. The custom T2 and Q statistics are already columns, so the monitor only aggregates them.

### Soft sensor (performance drift, needs labels)
- Join predictions to reference assays from LIMS when they arrive. Rolling RMSEP over the last 50 paired samples.
- Not built. The B1 limits say so: no reference-lab feedback loop.

### Agent (quality drift)
- Online, label-free: share of answers with removed citations, with injection flags, with `schema_ok = false`, with `approval.status = NOT_SUBMITTED`; tokens per answer; tool calls per answer.
- Online, human label: reviewer rejection rate and edit rate from `approval_decisions.reason`.
- Offline: weekly LLM-judge sample on 5% of production traces with the frozen judge prompt (`eval/archive/v1/judge_prompt_v1.md`), reported only after the judge is calibrated against QA ratings (DA-9 in 01). The two judges in the recorded run agree within one point on only 9% of cases, so the judge is not yet a reliable monitor.
- Provider drift: re-run the frozen eval monthly even with no change on our side. A provider can change the model behind an endpoint name.

## Cost per answer
- Per investigation: `cost_usd = input_tokens x price_in + output_tokens x price_out` (`Chat.cost_usd()` in `src/brc/agent/llm.py`, list prices in `PRICES`).
- Measured mean in the recorded run with Qwen3-Next-80B: USD 0.008, tokens only.
- Platform share: daily `system.billing.usage` for the agent endpoint, Vector Search, App and warehouse, divided by investigations that day. At low volume this share dominates (see [04-scale-and-cost.md](04-scale-and-cost.md)).
- Report both numbers. Token cost alone understates cost per answer at pilot volumes.

## Alert routing
| Alert | Severity | Routes to | Channel | Response time |
| --- | --- | --- | --- | --- |
| Any agent write with status other than PENDING, or a decided row without an audit row | P1 | on-call engineer and QA system owner | pager + email | 30 min, plant hours |
| Superseded or unknown citation shown to a reviewer | P2 | on-call engineer, QA reviewer lead | ticket + email | 1 working day |
| Soft sensor critical drift | P2 | PAT lead | email + Teams channel | same shift |
| Soft sensor warning drift | P3 | PAT lead | daily digest | next working day |
| App probe failure (PL-1) | P2 | on-call engineer | pager in plant hours | 30 min |
| Agent endpoint error rate or latency breach | P3 | on-call engineer | ticket | next working day |
| Daily spend over cap | P2 | product owner, on-call | email | same day; stop App if runaway |
| Injection flag rate above baseline | P3 | security contact | ticket | next working day |
| Eval or red-team gate failure | blocks release | release manager | pipeline | n/a |

Implementation: Databricks SQL alerts on the monitoring tables, with notification destinations for email, Teams and the on-call tool. On Snowflake, resource monitors already notify at 50% and 80% and suspend at 100% (`BRC_MONITOR` in B3a).

## Dashboards
1. **Quality operations (QA):** queue size and age, decisions per day, rejection rate, top rejection reasons, removed-citation rate, injection flags.
2. **Soft sensor (PAT):** flag rate per instrument per day with limit lines, predictions vs reference where available, model version in use.
3. **Service health (run team):** latency p50 and p95, errors, endpoint scale events, job runs.
4. **Cost (product owner):** USD per day by component, tokens and USD per investigation, investigations per day.

## On-call runbook skeleton
Detailed B2 steps are in `docs/runbook-b2.md`. This is the cross-system frame.

**Before you start**
- Find the alert, the environment and the time window.
- Open the dashboard for the affected component.
- If a GxP record may be affected (P1), call the QA system owner first. Do not edit any GxP table.

**P1: approval gate breach or audit mismatch**
1. Stop the App (`databricks apps stop`). The queue stays intact.
2. Revoke MODIFY on the queue from all non-human principals.
3. Export the affected rows and their Delta history (`DESCRIBE HISTORY`) as evidence.
4. Open a deviation on the system. QA decides on records already acted on.

**P2: wrong or superseded citation reached a reviewer**
1. Get the request id. Open the trace. Check `guard.raw_citations` and `guard.removed_citations`.
2. If the corpus metadata is wrong (`status`, `effective_from`), fix the source and rebuild the index (`b2-build-kb`).
3. If the guard missed it, roll back the agent alias and add a red-team or eval case in a new eval version.

**P2: soft sensor critical drift**
1. Confirm which instrument. Check for a recorded instrument, lamp or material change.
2. Tell the PAT lead that predictions on that instrument are flagged. Predictions are not deleted.
3. If an instrument changed: start the transfer procedure (paired tablets, PDS) under change control.

**P2: cost runaway**
1. Stop the App. Scale the agent endpoint to zero. Check eval jobs are not looping.
2. Look at tokens per investigation in traces. A rise usually means a step loop or bigger tool results.

**P3: latency or errors**
1. Check provider status and rate limits. The client retries 4 times with backoff (`llm.py`).
2. If it persists, switch to the second-choice endpoint only after it passes the eval gate.

**After any incident**
- Short record: what, when, impact, cause, fix, prevention. Link the change record if anything was rolled back.

## Gaps
- No inference tables, monitors, dashboards or alerts exist yet. This document is the specification for them.
- Tracing works locally and in jobs. Trace retention and access control on traces are not set (traces contain batch record text).
