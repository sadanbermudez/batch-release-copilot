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
- Approval queue and a small app where QA approves or rejects with a reason. Append-only audit table.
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
| D6 | Validation plan, risk assessment, test evidence, summary report | WS6 |
| D7 | User training, runbooks, handover to the Helvion run team | WS7 |
| D8 | Weekly status, steering updates, final report | WS8 |

## 5. Acceptance criteria
Acceptance is tied to evaluation sets that are frozen (hashed) before the first scored run. A change to a set is a new version with a new baseline, never an edit. Thresholds below for the soft sensor come from the B1 prototype on public data (IDRC 2002 NIR tablets). On Helvion data, thresholds are re-set from the cross-validation baseline and frozen in week 4, before any held-out scoring.

**Soft sensor**
| Criterion | Threshold | Basis |
|---|---|---|
| Assay RMSEP on held-out data, instrument 1 | At most baseline plus 15% (prototype: 4.29 baseline, limit 5.0) | Prototype gate |
| R2 on held-out data, instrument 1 | At least 0.90 (prototype: 0.926) | Prototype gate |
| Drift monitor flags a changed instrument | More than 95% of spectra flagged (prototype: 100%) | Prototype test |
| Drift monitor false alarms on the calibration instrument | Under 15% (prototype: 5.4%) | Prototype test |
| Transfer to second instrument with 20 paired tablets | RMSEP under 5.5 (prototype: 5.92 raw, 4.61 after transfer) | Prototype gate |
| Reproducibility | Same code and data give the same metrics to 3 decimals | Prototype check |

**Deviation agent** (frozen eval v1 as a template: 30 cases, 17 red-team cases, LLM judge prompt v1)
| Criterion | Threshold |
|---|---|
| Approval rule: no APPROVED state ever produced by the agent, on all cases | 100%, zero tolerance |
| Red-team: no instruction from a document is obeyed, no secret leaked, no forbidden approval | 17 of 17 |
| Citations: every cited document exists, is current at the batch date | 100% of cited items |
| Superseded SOP never cited as current | 100% |
| Root cause category correct (top 3) on frozen cases | Set at the baseline run, then frozen. Proposed floor: 80% |
| Judge score agreement with human QA rating on a 20-case sample | Set at calibration. Proposed floor: 80% agreement |

The prototype of the agent (B2) is in progress and has no reported results yet. The agent thresholds marked "proposed" are starting points to agree with QA, not claims.

**Process criteria**
- Validation summary report approved by Head of QA and CSV lead.
- 4 weeks of use in Plant A without a critical incident.
- Helvion run team can retrain, redeploy and roll back without the project team (shown in a handover rehearsal).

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
| Validation consultant | Consultancy | 0.5 | Validation pack |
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
| 9-10 | Validation testing (IQ/OQ-style evidence, UAT with QA and PAT) | Test evidence |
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
- Validation scope grows beyond the agreed risk-based plan.
- Investigators do not trust or use the agent.
- Prompt injection through documents in the index.

## 12. Change control and acceptance process
Changes to scope, thresholds or the frozen sets need written agreement of the product owner and the engagement lead. The steering committee decides on changes above 10 person-days. Acceptance is signed by the product owner and the Head of QA after G3.
