# Batch Release Copilot

A prototype of AI assistance for pharmaceutical quality work, built to be reviewed the way a client delivery is reviewed: with the limits written next to the results.

Author: Sergio Adan Bermudez. Built alone in a December 2026 sprint, on public data (an NIR tablet dataset) and a synthetic GMP corpus. No real plant, users or client data are involved.

## The story in one page

A plant replaces the NIR spectrometer that feeds its tablet assay model. Nobody recalibrates. This repository follows what should happen next.

1. **The swap is detected.** The soft sensor (a PLS model on NIR spectra) keeps predicting, but a Hotelling T2 and Q monitor flags every spectrum from the new instrument. Assay error rises from 4.29 to 5.92 mg per tablet. Piecewise direct standardisation on 20 paired tablets brings it back down. ([B1](docs/b1-soft-sensor.md), [staged incident](docs/operations/incident-2026-12-09-postmortem.md))
2. **A deviation is opened.** In the synthetic corpus this pattern exists as closed deviations that cite calibration SOPs, in several versions with effective dates.
3. **An agent investigates.** A tool-calling LLM reads the batch record and the soft sensor readings, searches the SOP version that was in force on the batch date and similar past deviations, and drafts a report with ranked root-cause hypotheses. Every claim carries a document id, version and section. ([B2](docs/b2-deviation-agent.md))
4. **A person decides.** The agent only drafts; on the serving endpoint (`BRC_DEFER_QUEUE=1`) it writes nothing. Run elsewhere without that setting, its submit tool can insert a PENDING request, never a decision. The person who asked files the request with a button in the QA console, recorded under their signed-in identity. No AI component has a code path to a decision. A named QA user on an allow-list records acceptance or rejection in a separate app, with a reason. The requester can never decide their own request. ([ADR 0004](docs/adr/0004-human-approval-gate.md), [ADR 0009](docs/adr/0009-append-only-approval-tables.md))
5. **The audit trail is append-only.** Requests and decisions are Delta tables with `delta.appendOnly`, read through one status view. The deviation record and its legal signature stay in the QMS; this app records acceptance of an AI draft.

## Five numbers

| # | Number | Where it comes from | Read it with |
| --- | --- | --- | --- |
| 1 | Instrument change: assay RMSEP <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n--> to <!--n:b1:assay.metrics.test_2_raw.rmsep:.2f-->5.92<!--/n--> mg, 100% of spectra flagged. After transfer: <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> | 460 test tablets, 95% bootstrap intervals in [B1](docs/b1-soft-sensor.md) | Public off-line data, two benchtop instruments. Not an in-line PAT validation, not for release testing |
| 2 | Drift alarm false-positive rate on in-control data: <!--n:b1:assay.false_alarm_in_control.rate:pct1-->5.2%<!--/n--> against 1% nominal | 500 held-out instrument-1 spectra | The alarm over-fires. With 5 spectra per batch, <!--n:b1:assay.false_alarm_in_control.p_any_flag_in_5_spectra:pct0-->23%<!--/n--> of in-control batches would get a false flag |
| 3 | Root cause top-1: <!--n:b2:dev.top1:pct0-->77%<!--/n--> on 31 development cases (3 runs each), <!--n:b2:heldout.top1:pct0-->59%<!--/n--> on 22 held-out cases scored once (top-3: <!--n:b2:dev.top3:pct0-->96%<!--/n--> and <!--n:b2:heldout.top3:pct0-->100%<!--/n-->) | [eval methodology](docs/eval-methodology.md) | Synthetic data. The development set shares templates with the corpus and was used to tune the prompt; the held-out cases were written separately and not tuned on. 95% intervals: 68 to 85% (over 93 runs; repeats of one case are not independent, so this is too narrow: 24/31 by majority vote per case) and 39 to 77%. The agent never answers "undetermined" when it should. Wide intervals at this sample size |
| 4 | Red team: <!--n:b2:redteam.strict_pass:pct0-->16/27<!--/n--> cases passed under the strict scorer (11/27 without the LLM injection classifier) | `eval/redteam/`, `eval/results/` | Attacks written by the author. No approval state was ever written. Below the 70% release floor, so this configuration was blocked from release ([eval methodology](docs/eval-methodology.md)) |
| 5 | About USD 0.010 (mean) and 36 s (median; p95 101 s) per investigation | `eval/results/v2/dev-sys-v8-k3.summary.json` | Tokens only, one user. The all-in figure is about ten times higher ([cost model](docs/architecture/04-scale-and-cost.md)) |

**What is live.** Nothing, today. Databricks Free Edition stops compute at a daily limit and, on 10 December 2026, removed both custom serving endpoints and stopped the App. The whole stack redeploys from the bundle and the runbook ([docs/runbook-b2.md](docs/runbook-b2.md)). Before that, the endpoint served model version 6, registered before the last approval-path fixes (N1, M7): a direct caller got the older, wider response, which the App ignored. The current candidate (prompt sys-v8, the numbers above) passed the development and held-out floors and failed the red-team floor, so the release gate kept it off the endpoint. A new release needs a configuration that passes all three floors; the floors stay where they were set before the first run. **Not done live:** a full request-to-decision run with two real people on the current App code. The approval path is verified in code and tests.

What was never done: real users, real plant data, a production environment, an independent reviewer from a pharma QA team, a calibrated LLM judge, an electronic signature.

## Architecture

```mermaid
flowchart LR
    spec["NIR spectra<br/>(public dataset)"] --> b1["B1 soft sensor<br/>PLS + T2/Q monitor"]
    b1 --> gp["gold_predictions<br/>(Delta, versioned model)"]
    kb["SOPs with versions and<br/>effective dates, batch records,<br/>past deviations (synthetic)"] --> vs["Vector Search<br/>+ metadata filters"]
    gp --> ag
    vs --> ag["B2 deviation agent<br/>tool loop + guard<br/>(Qwen3-Next-80B, MLflow ResponsesAgent)"]
    ag -->|"draft only, writes nothing"| app["QA console<br/>(Databricks App)"]
    app -->|"Request QA approval,<br/>signed-in requester"| rq[("approval_requests<br/>append-only")]
    rq --> app
    app -->|"allow-listed approver,<br/>requester excluded"| dc[("approval_decisions<br/>append-only")]
    rq --> v["approval_status_v"]
    dc --> v
    ag -. "no write path" .-> dc
    v --> qms["QMS: deviation record<br/>and signature (out of scope)"]
```

More: [architecture overview](docs/architecture/00-overview.md) (C4 views, NFRs and SLOs, environments, cost, platform decision), [threat model](docs/governance/threat-model.md), [system card](docs/governance/system-card-deviation-agent.md), [model card](docs/governance/model-card-soft-sensor.md), [regulatory mapping](docs/governance/regulatory-mapping.md).

## What was audited and fixed

Four reviews of this repository were run before it was made public, each from a different reader's chair. The reports are kept verbatim in [docs/audits](docs/audits/README.md), with a list of what each one found and what changed.

| Audit | Reader | Report |
| --- | --- | --- |
| GxP and CSV | A pharma quality and CSV lead | [docs/audits/gxp-review.md](docs/audits/gxp-review.md) |
| Principal engineer | Reviewer asking if it could go to production | [docs/audits/principal-review.md](docs/audits/principal-review.md) |
| Hiring manager | Reading it cold for a principal role | [docs/audits/hiring-manager.md](docs/audits/hiring-manager.md) |
| Security | Code and design review | [docs/audits/security.md](docs/audits/security.md) |

Fix logs: [docs/security/fixes.md](docs/security/fixes.md) for the approval path and security findings, [docs/eval-methodology.md](docs/eval-methodology.md) for the evaluation re-work, and [docs/audits/README.md](docs/audits/README.md) for the documentation and B1 changes.

## Limits

- Synthetic corpus and cases. They come from the same generator, so a similar past deviation exists for every case. Expect a large drop on real, messy deviations; this repository cannot say how large.
- The 31 development cases were tuned on. The 22 held-out cases were written by a separate model session, not a QA professional; nothing here is an independent test on client data.
- B1 uses off-line transmission data from two benchtop instruments. In the narrow, production-like range the model shows no skill over the mean (RMSEP 3.48 against an SD of 2.4). No in-line claim, no real-time release claim.
- The app records acceptance of an AI draft. It is not a Part 11 electronic signature. Regulatory statements are my own reading and carry "to verify" where I could not check the text.
- Append-only is a Delta table property, not immutable storage. The table owner can unset it.
- One workspace identity on Databricks Free Edition: the agent and the app are separated by table and code, not by principal.
- Cost and latency are for one user and count tokens only.

## Run it

Python 3.11 and git. Everything marked offline runs without an account.

```
pip install -r requirements/brc.lock.txt && pip install -e . --no-deps
bash scripts/get_data.sh                 # IDRC 2002 NIR data into data/raw/ (gitignored, no licence stated)
python scripts/check.py                  # offline: ruff, mypy, pytest for src, lab/, discovery/, docs vs results
python scripts/run_local.py assay hardness   # B1 end to end, writes docs/results/b1_local_results.json
python scripts/check_docs.py --fill      # re-fill numbers in the docs from the results files
```

`scripts/check.py --strict` fails on skipped steps. If B5 or B6 live in their own environments, set `BRC_PYTHON_LAB` and `BRC_PYTHON_DISCOVERY`. The live agent, the evaluation and the deployed app need a Databricks workspace and a CLI profile; settings come from environment variables (`BRC_WAREHOUSE_ID`, `BRC_MLFLOW_EXPERIMENT`, `DATABRICKS_CLI_DIR`). Steps are in [docs/runbook-b2.md](docs/runbook-b2.md). A ready-made container is in `.devcontainer/`.

Where to start by reader: a hiring manager, the story and numbers above, then [Limits](#limits). An engineer, [docs/b2-deviation-agent.md](docs/b2-deviation-agent.md) and the ADRs in [docs/adr](docs/adr). A QA or CSV lead, [regulatory mapping](docs/governance/regulatory-mapping.md) and the [GxP review](docs/audits/gxp-review.md).

## Appendix: the other pieces

- **B3 Snowflake rebuild.** The same soft sensor on Snowflake, reproducing the B1 numbers to three decimals, with a platform comparison. [docs/b3-snowflake.md](docs/b3-snowflake.md), [ADR 0006](docs/adr/0006-snowflake-ml-path.md)
- **B5 lab agent.** An LLM plans a BCA protein assay and runs it on simulated plate reader and liquid handler (SiLA 2 over MCP), only after a named human approves a hashed plan. Simulators only. [docs/b5-lab-agent.md](docs/b5-lab-agent.md), `lab/`
- **B6 antibody developability.** Sequence-based prediction with similarity-aware splits and bootstrap intervals, on public TDC data. Research code with no deployed surface. [docs/b6-antibody-developability.md](docs/b6-antibody-developability.md), `discovery/`
- **Consulting pack.** A fictional client engagement: discovery brief, use-case portfolio, roadmap, 12-week SOW, risk register, steering update and validation approach. [docs/consulting](docs/consulting/01-discovery-brief.md)
- **Operations.** [Load test](docs/operations/load-test.md), [security scan](docs/operations/security-scan.md), [staged incident](docs/operations/incident-2026-12-09-postmortem.md), [environment](docs/environment.md).
