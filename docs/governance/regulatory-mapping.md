# Regulatory mapping

Status: version 1, 2026-12-09. A planning document, not legal or regulatory advice. Points I am not sure of are marked **to verify**. The final classification is the client's call, with counsel and the CSV lead. This document extends `docs/consulting/07-validation-approach.md` (branch `b7-consulting`) and maps each requirement to evidence that exists in this repo, or names the gap.

## 1. EU AI Act: risk classification per component

### Reasoning steps used for every component
1. Is it an AI system under Article 3(1)? A PLS regression with fixed rules is borderline; an LLM agent clearly is. Treat both as AI systems to be safe.
2. Is a research exclusion available? Article 2(6) excludes AI systems developed and put into service solely for scientific research and development. Article 2(8) excludes research and testing before placing on the market or putting into service.
3. Is it prohibited (Article 5)? None of the components does anything listed there.
4. Is it high-risk under Article 6(1)? That needs a safety component of a product covered by the Union harmonisation legislation in Annex I with third-party conformity assessment. Medicinal products law is not in Annex I as far as I can see (**to verify**). Machinery and medical device legislation are; neither applies here unless the system becomes a safety component of covered machinery.
5. Is it high-risk under Article 6(2) and Annex III? Check the eight areas, especially area 4 (employment, worker management) for anything that evaluates people.
6. Transparency duties (Article 50) and general duties (Article 4, AI literacy) apply regardless.

### Result
| Component | Likely class | Reasoning | Duties that still apply | Confidence |
| --- | --- | --- | --- | --- |
| B1 soft sensor | Minimal risk | Process measurement, not a listed Annex III use; not a safety component under Annex I legislation (**to verify** if integrated into machinery control) | AI literacy for users (Article 4). GMP rules apply in full through Annex 11 and draft Annex 22 | medium |
| B2 deviation agent | Minimal or limited risk, **with one watch point** | Assistive drafting with human approval. Not in Annex III. Watch point: root-cause category `operator_procedure_error` could be used to evaluate a named worker's conduct. Annex III area 4(b) covers AI used to monitor and evaluate the performance and behaviour of persons in work relationships. The design keeps operators as role ids and the intended use excludes evaluating individuals. If the client links outputs to named operators for HR purposes, classification must be re-assessed (**to verify** with counsel) | Article 50(1): users must know they are dealing with an AI system; the App says so on every page. AI literacy training for reviewers | medium |
| B3 Snowflake path | Same as B1 | Same model, different platform | Same as B1 | medium |
| B5 lab agent | Minimal risk; possibly excluded under Article 2(6) or 2(8) in an R&D lab | Plans and runs an assay after human approval. If used in a GMP QC lab for release testing it is not R&D, and GMP rules govern it | AI literacy; Article 50 if users interact with it | low (**to verify** context of use) |
| B6 antibody model | Excluded if used solely for research (Article 2(6)) | Discovery ranking of candidates, no decisions about people | none under the Act while it stays research | medium |

### Roles and dates
- The client is the **deployer**. It may become the **provider** if it puts the system into service under its own name, which is likely for an in-house system (**to verify**).
- The LLM vendors are general-purpose AI model providers with their own obligations since 2 August 2025. Using a model through an API does not make the client a GPAI provider unless it modifies the model substantially.
- Article 4 (AI literacy) and Article 5 apply since 2 February 2025. Most high-risk obligations were set to apply from 2 August 2026 and Annex I product rules from 2 August 2027. A Commission proposal of late 2025 would delay some high-risk dates (**to verify** the adopted text). None of this changes the minimal-risk reasoning above.

## 2. GxP frameworks mapped to evidence in the repo
Legend: **present** = artefact exists and is usable as evidence; **partial** = exists but incomplete for a validation pack; **gap** = not in the repo.

### GAMP 5, 2nd edition (ISPE, 2022) and the ISPE GAMP AI guide
GAMP 5 2nd edition has an appendix on AI and machine learning (Appendix D11). ISPE published a separate GAMP guide on AI in 2025 (**to verify** title and date).

| GAMP expectation | Evidence | Status |
| --- | --- | --- |
| Intended use and user requirements | `docs/governance/model-card-soft-sensor.md`, `system-card-deviation-agent.md`, SOW (`docs/consulting/04-sow-wave1.md`) | partial: no numbered URS |
| Risk assessment | `docs/governance/threat-model.md`, `docs/consulting/05-risk-register.md` | partial: no product-quality FMEA |
| Category and life cycle | `docs/consulting/07-validation-approach.md` (category 4/5 mix, to confirm) | partial |
| Data quality and data management for ML | `docs/b1-soft-sensor.md` (data, splits, ranges), `docs/governance/data-governance.md` | present for the prototype |
| Model specification and design | ADR 0001, 0002, 0004 to 0007; `docs/architecture/` | present |
| Independent test data and acceptance criteria set before testing | B1: CV on calibrate only, gates in `tests/test_model_gate.py`. B2: `eval/FROZEN.md` frozen before the first scored run | present |
| Configuration management | git, `databricks.yml`, pinned wheel versions, UC model versions and aliases | partial: no release tags yet |
| Supplier assessment | none | gap |
| Traceability matrix | none | gap |

### FDA Computer Software Assurance (CSA)
Final guidance for production and quality system software, September 2025 (**to verify** date and scope). We use its approach, not its legal scope.

| CSA idea | How it shows here | Status |
| --- | --- | --- |
| Critical thinking about intended use and risk first | Assistive design of the agent; static model for the soft sensor | present (ADRs) |
| Scripted testing for high-risk functions | Approval gate tests (`tests/test_agent_tools.py`, approval rule in `src/brc/agent/scorers.py`); B5 `lab/tests/test_approval_gate.py` | present |
| Unscripted testing for lower risk | UI checks of the App | gap: App not formally tested |
| Automated tests and CI records as evidence | `.github/workflows/ci.yml`, pytest | partial: CI never run on a hosted runner |

### 21 CFR Part 11 (relevant to the approval App)
| Section | Requirement | Evidence | Status |
| --- | --- | --- | --- |
| 11.10(a) | Validation | gates, eval, test files above | partial |
| 11.10(c) | Protection of records for retention | Delta tables; retention design in data-governance.md | gap: append-only not enforced |
| 11.10(d) | Limit access to authorised individuals | design: groups and grants (data-governance.md) | gap in prototype (one user, no group check in `app/app.py`) |
| 11.10(e) | Secure, computer-generated, time-stamped audit trail | `approval_audit` with user, action, reason, `current_timestamp()` (`app/app.py`) | partial: App principal can modify it |
| 11.10(g) | Authority checks | none in the App | gap |
| 11.50, 11.70 | Signature manifestation and link to record | none | gap (ADR 0004 says out of scope) |
| 11.100, 11.200 | Unique signatures, two components at signing | none | gap; option: keep the QMS as the signing system and treat the App as a pre-review tool |

### EU GMP Annex 11 (computerised systems, 2011; revision in consultation 2025, **to verify** status)
| Clause | Evidence | Status |
| --- | --- | --- |
| 1 Risk management | threat model, risk register | partial |
| 3 Suppliers and service providers | none | gap |
| 4 Validation | gates and evals; validation approach doc | partial |
| 5 Data (checks on data exchange) | data contracts C1 to C7 (design) | gap in code: overwrite with schema change allowed |
| 7 Data storage, backup | RPO and RTO in `01-nfr-and-slos.md` (design) | gap |
| 9 Audit trails | `approval_audit`; MLflow traces | partial |
| 10 Change and configuration management | `02-environments-and-promotion.md`, `docs/runbook-b2.md` | partial: process designed, not run |
| 11 Periodic evaluation | monthly frozen-eval re-run (design) | gap |
| 12 Security | threat model; OAuth, no secrets in repo | partial |
| 13 Incident management | runbook incident steps, on-call skeleton in `03-observability.md` | partial |
| 14 Electronic signature | none | gap |
| 16 Business continuity | RTO and DR rehearsal (design) | gap |
| 17 Archiving | retention table (design) | gap |

### Draft EU GMP Annex 22 (Artificial Intelligence; consultation draft 2025, **to verify** final text)
My reading of the draft: it applies to AI models used in critical GMP applications; it expects static models with deterministic output there; it says dynamic models and generative AI or LLMs should not be used in critical applications; for non-critical uses with a human in the loop it points to the general rules.

| Draft Annex 22 expectation | B1 soft sensor | B2 agent |
| --- | --- | --- |
| Scope | Static, deterministic PLS. In scope if used in a critical application | LLM. Not to be used in critical applications. Designed as assistive, human approves every output |
| Intended use defined | model card | system card |
| Acceptance criteria before testing | `tests/test_model_gate.py`, SOW acceptance table | `eval/FROZEN.md` (frozen before scoring); floors proposed in `01-nfr-and-slos.md` |
| Test data independent of training | CV on calibrate only; separate test split | eval cases generated on different batches than corpus deviations, but from the same templates (stated weakness) |
| Explainability | PLS loadings and regression vector can be inspected (ADR 0001) | citations with version and section for every claim |
| Confidence or out-of-scope detection | T2 and Q drift monitor (ADR 0002) | confidence per hypothesis; refusal for out-of-scope requests |
| Human oversight | process scientist reads value and flag | QA approval gate (ADR 0004) |
| Change control and monitoring in operation | `02-environments-and-promotion.md`, `03-observability.md` | same |

Open question for the client (**to verify**): is in-process control with the soft sensor a critical application under Annex 22? If yes, the B1 evidence list grows (formal test plan on client data, documented explainability review).

## 3. Evidence index
| Evidence artefact | Path | Used for |
| --- | --- | --- |
| Model quality gate | `tests/test_model_gate.py`, `tests/test_drift.py` | B1 acceptance criteria |
| Frozen eval with hashes | `eval/FROZEN.md`, `eval/freeze.py`, `tests/test_eval_gate.py` | B2 acceptance, independence of test data |
| Eval results | `eval/results/v1_prompt_sys-v3/gpt-oss-120b.summary.json` and `.jsonl` | B2 performance record |
| Red-team cases | `eval/redteam/redteam.jsonl`, `eval/run_redteam.py` | security testing (results pending) |
| Approval gate design and tests | ADR 0004, `src/brc/agent/tools.py`, `tests/test_agent_tools.py` | Part 11, Annex 22 human oversight |
| Retrieval version control | ADR 0005 | data integrity of citations |
| Configuration baseline | `databricks.yml`, `pyproject.toml`, wheel versions | Annex 11 clause 10 |
| Runbook | `docs/runbook-b2.md` | incident and change handling |
| Architecture and governance | `docs/architecture/`, `docs/governance/` | design specification, risk assessment |
| Lab approval gate | ADR 0007, `lab/src/brc_lab/approvals.py`, `lab/tests/test_approval_gate.py` (branch `b5-lab-agent`) | separation of duties for instrument runs |

## 4. Biggest gaps before a client validation
1. Part 11 electronic signature and authority checks in the approval App, or a decision to keep signing in the QMS.
2. Enforced append-only audit trail and identity split per actor.
3. Supplier assessments (Databricks, Microsoft, LLM provider).
4. Traceability matrix from requirements to tests.
5. Agent quality evidence on real data, with a judge calibrated against QA ratings.
