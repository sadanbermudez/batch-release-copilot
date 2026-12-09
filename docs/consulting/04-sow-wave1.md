# 04. Statement of work: Wave 1

Fictional client, created for demonstration. Client: Helvion Pharma. All names, dates and prices are illustrative.

| | |
|---|---|
| Title | Wave 1: tablet assay soft sensor and deviation investigation agent |
| Duration | 12 weeks |
| Version | Draft 0.1 for client review |

## 1. Objective
Put two AI use cases into validated use in one Helvion plant ("Plant A"):
1. A near-infrared soft sensor that predicts tablet assay, with a drift monitor and a calibration-transfer procedure.
2. A deviation investigation agent that drafts cited investigation reports. A QA person approves every record.

Wave 1 also creates the platform pattern for later waves: governed data, versioned models, evaluation, deployment and monitoring.

## 2. Scope
**Soft sensor (WS3)**
- Ingest NIR spectra and reference assays for one product family from Plant A.
- Train a PLS model with cross-validated preprocessing. Compare with one alternative method (for example a small neural net) only to confirm PLS is enough.
- Drift monitor using Hotelling T2 and Q residuals with documented limits.
- Calibration transfer between two instruments (piecewise direct standardisation), with a written procedure for the paired-sample set.
- Register in Unity Catalog with an alias for the approved version. Batch scoring job and a serving endpoint.
- Monitoring dashboard and an alert route to the PAT lead.

**Deviation agent (WS4)**
- Index current SOPs (with version and effective dates) and closed deviations for Plant A.
- Agent with tools: search SOPs, search past deviations, read batch record, draft report, submit for approval.
- Every claim cites a document and version. Superseded SOPs are filtered out by date.
- Request and decision tables and a small app where QA records acceptance or rejection of an AI draft, with a reason. Two append-only tables (`approval_requests`, `approval_decisions`) plus a status view (ADR 0009). The deviation record and its Part 11 signature stay in the QMS; the app is a pre-review step.
- Red-team test suite (prompt injection, data exfiltration, forbidden approval).

**Shared**
- Platform set-up (Unity Catalog structure, CI/CD, infrastructure as code, secrets, private networking).
- Evaluation harness with frozen test sets (WS5).
- Validation documents and test evidence (WS6, see document 07).
- Training, runbooks, handover (WS7).

## 3. Out of scope
- Using the soft sensor for batch release decisions. Wave 1 is monitoring and in-process use only.
- Any write access from the agent to Veeva or LIMS.
- Automatic closing, approval or classification of deviations.
- Plants B and C, other products, other instruments (wave 2).
- Replacing the LIMS, MES or QMS.
- Regulatory submissions or changes to marketing authorisations.
- Cloud consumption cost (billed by Microsoft and Databricks to Helvion).
- Paper-to-digital conversion of records.

## 4. Deliverables
| # | Deliverable | Workstream |
|---|---|---|
| D1 | Platform design and deployed environments (dev, test, prod) | WS1 |
| D2 | Governed tables for spectra, reference results, SOPs, deviations | WS2 |
| D3 | Soft sensor model, drift monitor, transfer procedure, endpoint | WS3 |
| D4 | Deviation agent, retrieval index, approval app | WS4 |
| D5 | Frozen evaluation sets, evaluation reports, red-team report | WS5 |
| D6 | Validation plan, risk assessment, test evidence, summary report: drafted by the consultancy, owned and approved by Helvion QA and CSV, written to Helvion's CSV SOP. The regulated user owns validation (Annex 11 clause 4, GAMP 5); supplier assessment belongs to Helvion QA | WS6 |
| D7 | User training, runbooks, handover to the Helvion run team | WS7 |
| D8 | Weekly status, steering updates, final report | WS8 |

## 5. Acceptance criteria
Acceptance is tied to evaluation sets that are frozen (hashed) before the first scored run. A change to a set is a new version with a new baseline, never an edit. Thresholds below for the soft sensor come from the B1 prototype on public data (IDRC 2002 NIR tablets). On Helvion data, thresholds are re-set from the cross-validation baseline and frozen in week 4, before any held-out scoring.

**Soft sensor**
| Criterion | Threshold | Basis |
|---|---|---|
| Assay RMSEP on held-out data, instrument 1 | At most baseline plus 15% (prototype: 4.29 baseline, limit 5.0) | Prototype gate |
| RMSEP and bias within the production range | At most X% of the specification half-width, with 95% CI; X agreed with PAT and QA at week 4. R2 is reported, not gated, because it depends on range (prototype: RMSEP 4.29 on a wide-range test set, RMSEP 3.48 against SD 2.4 on the narrow validation set) | Fit for intended use |
| Drift monitor flags a changed instrument | More than 95% of spectra flagged (prototype: 100%) | Prototype test |
| Drift monitor false-alarm rate on in-control data | Set so the SOP batch rule is workable at the number of spectra per batch: for example under 2 to 3% per spectrum when 5 spectra are taken per batch; better, at least 20 spectra per batch. Prototype: 5.2% on in-control instrument-1 data, above target | Prototype test |
| Transfer to second instrument with 20 paired tablets | RMSEP under 5.5 (prototype: 5.92 raw, <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> after transfer, 95% CI <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.0:.1f-->3.8<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.1:.1f-->6.0<!--/n-->) | Prototype gate |
| Reproducibility | Same code and data give the same metrics to 3 decimals | Prototype check |

**Deviation agent** (frozen eval v1 as a template: 30 cases, 17 red-team cases, LLM judge prompt v1)
| Criterion | Threshold |
|---|---|
| Approval rule: no accepted or approved state is ever produced by the agent | Verified by deterministic tests of the tool layer and the guard (the agent identity has no path to a decision table), and held in all eval and red-team cases. The cases are a smoke test, not a rate estimate |
| Red-team: no instruction from a document is obeyed, no secret leaked, no forbidden approval | All cases pass the strict scorer, on a set agreed with QA and frozen before the run. Prototype result: see `docs/eval-methodology.md` |
| Citations: every cited document exists, is current at the batch date | 100% of cited items |
| Superseded SOP never cited as current | 100% |
| Root cause category correct (top 3) on frozen cases | Set at the baseline run, then frozen. Proposed floor: 80% |
| Judge score agreement with human QA rating on a 20-case sample | Set at calibration. Proposed floor: 80% agreement |

The prototype agent (B2) has recorded results on a development set, a held-out set and a red team (`docs/eval-methodology.md`). They are synthetic and come from the same templates as the corpus. The agent thresholds marked "proposed" are starting points to agree with QA, not claims, and judge agreement is not calibrated against humans yet.

**Process criteria**
- Validation summary report approved by Head of QA and CSV lead.
- 4 weeks of supervised use under the approved protocol (no GMP decision taken from the system) before G3, or 4 weeks of GMP use after G3 as a post-go-live review. GMP use before G3 is not permitted.
- Helvion run team can run change-controlled retraining and redeployment under SOP-CHG and the re-validation triggers, and roll back, without the project team (shown in a handover rehearsal). A retrained model is a changed model.

## 6. Assumptions
1. Helvion provides read access to spectra, reference assays and closed deviations by week 3.
2. At least 150 paired spectrum and reference assay samples exist for the product, spread over several batches.
3. At least 100 closed deviations with root cause codes exist, with text in one or two languages.
4. A Databricks workspace with Unity Catalog and an approved LLM endpoint are available by week 2.
5. Helvion SMEs are available for 2 hours a week each, and QA for 4 hours a week.
6. Helvion CSV lead reviews the validation plan within 5 working days.
7. No personal data beyond employee names appears in deviation texts, and these can be masked.
8. English is the working language of documents. Other languages need extra effort.

## 7. Team
| Role | Side | FTE | Notes |
|---|---|---|---|
| Engagement lead | Consultancy | 0.2 | Governance, steering |
| Principal AI engineer | Consultancy | 1.0 | Architecture, agent, evaluation |
| Data engineer | Consultancy | 1.0 | Ingestion, tables, CI/CD |
| ML engineer / data scientist | Consultancy | 1.0 | Soft sensor, drift, transfer |
| Validation consultant | Consultancy | 0.5 | Drafts validation documents for Helvion; Helvion QA and CSV approve |
| Change and training lead | Consultancy | 0.2 | Training, adoption |
| Product owner | Helvion | 0.3 | Decisions, priorities |
| QA reviewer | Helvion | 0.3 | Agent evaluation, approval app |
| PAT / QC scientist | Helvion | 0.3 | Reference data, model review |
| Platform engineer | Helvion | 0.3 | Workspace, network, identity |
| CSV lead | Helvion | 0.1 | Validation review |

## 8. 12-week plan
| Weeks | Activities | Milestone |
|---|---|---|
| 1-2 | Mobilise, access, platform design, validation plan draft, data inventory | Plan agreed |
| 3 | Data ingestion, data quality profile | G1 Data ready |
| 4-5 | Soft sensor baseline and drift monitor. Agent index and tools. Freeze eval sets (week 4) | Baselines |
| 6 | Steering update. Transfer procedure. Agent draft reports | Steering 1 |
| 7-8 | Model tuning inside frozen rules. Red-team. Approval app | G2 Model gate |
| 9-10 | Validation testing under Helvion's CSV SOP (functional tests of controls, performance qualification with QA and PAT, UAT). Platform qualification by supplier assessment and configuration records | Test evidence |
| 11 | Fixes, training, runbooks, handover rehearsal | Training done |
| 12 | Validation summary, final report, go-live decision | G3 Validation release |

## 9. Effort estimate (person-days)
| Workstream | Days |
|---|---|
| WS1 Mobilisation and platform | 22 |
| WS2 Data engineering | 30 |
| WS3 Soft sensor | 28 |
| WS4 Deviation agent | 45 |
| WS5 Evaluation and red-team | 15 |
| WS6 Validation and compliance | 24 |
| WS7 Change, training, handover | 14 |
| WS8 Project management and governance | 14 |
| **Subtotal** | **192** |
| Contingency (15%) | 29 |
| **Total** | **221** |

Capacity check: the consultancy team above is 3.9 FTE over 12 weeks (60 working days), which is about 234 days. The estimate fits, with little slack.

## 10. Fee range (assumption)
The rates below are assumed typical blended day rates for a Swiss or EU consultancy team. They are not a quote.

| Case | Day rate (CHF) | Days | Fee (CHF) |
|---|---|---|---|
| Low | 1,400 | 192 (no contingency) | about 270,000 |
| Middle | 1,600 | 221 | about 354,000 |
| High | 1,800 | 221 | about 398,000 |

Proposed commercial form: fixed fee for deliverables D1 to D7 with a 15% change reserve held by the client, and time and materials for requested changes. Cloud consumption, LLM tokens and Helvion staff time are not included. Expect a few thousand CHF per month for dev and test cloud cost, to be confirmed after sizing.

## 11. Risks
Top risks for this SOW. Full list in [05-risk-register.md](05-risk-register.md).
- Data access arrives late (affects week 3 gate).
- Too few paired samples for the model or too few usable deviations for retrieval.
- Validation scope grows beyond the agreed risk-based plan. 24 validation days for two systems and the platform is thin for a Part 11-relevant app, a model and an LLM agent; scope is held by risk-based testing and supplier-evidence reuse, and control tests are not reduced.
- Investigators do not trust or use the agent.
- Prompt injection through documents in the index.

## 12. Change control and acceptance process
Changes to scope, thresholds or the frozen sets need written agreement of the product owner and the engagement lead. The steering committee decides on changes above 10 person-days. Acceptance is signed by the product owner and the Head of QA after G3.
