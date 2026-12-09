# 07. Validation approach

Fictional client, created for demonstration. Client: Helvion Pharma.

This is a planning document, not legal or regulatory advice. Where I am unsure of a detail, it is marked "to verify". The final plan must be agreed with Helvion QA, the CSV lead and, where needed, a regulatory specialist.

## Frameworks used
| Framework | Use here |
|---|---|
| **GAMP 5, 2nd edition (ISPE, 2022)** | Risk-based life cycle for computerised systems. Software categories and scalable effort. The 2nd edition adds guidance on critical thinking and CSA-style testing. It has no full chapter for machine learning. ISPE has a separate guide on AI (published 2025, to verify exact title and scope). |
| **CSA (FDA Computer Software Assurance)** | FDA guidance finalised in September 2025 for production and quality system software (to verify date and scope: it covers device manufacturers under the QMSR). We use its approach, not its legal scope: risk-based assurance, unscripted testing for lower risk, and records proportionate to risk. |
| **EU GMP Annex 11 (computerised systems)** | Applies to Helvion's EU sites. Covers risk management, validation, data integrity, audit trails, electronic signatures, change and incident handling, supplier assessment. A revision of Annex 11 was published as a draft in 2025 (to verify status). |
| **21 CFR Part 11** | Applies to US-regulated electronic records and signatures. Relevant to the approval app: unique user, signature meaning, audit trail, record retention. |
| **Draft EU GMP Annex 22 (Artificial Intelligence)** | Consultation draft published in 2025 alongside the Annex 11 revision (to verify). As I understand it: it covers AI models used in critical GMP applications, requires a defined intended use, test data that is independent of training, acceptance criteria, and human oversight. It limits scope to static models with deterministic output and says dynamic, continuously learning models and generative AI or LLMs should not be used in critical GMP applications. For non-critical use with a human in the loop, it points to the general rules. This is why the agent is designed as assistive. Check the final text. |
| **EU AI Act** | Risk tiers. Likely minimal or limited risk for these uses, but the classification is the client's legal call (to verify with counsel). General obligations such as AI literacy may still apply. |
| **ALCOA+** | Data integrity principles for all records the systems create or use. |

## Principle
Effort follows risk to patient safety, product quality and data integrity. A system that makes a decision alone gets more evidence. A system that suggests and a trained person decides gets less, as long as the person can really check the suggestion.

## Intended use and risk classification
| | Soft sensor | Deviation agent |
|---|---|---|
| Intended use | Predict assay from NIR spectrum for monitoring and in-process decisions. Not for release in wave 1. In-process decisions only where an SOP defines the action. Use in place of release testing (RTRT) needs approval of the control strategy by the authority and is out of scope | Draft investigation text and root cause hypotheses with citations. QA reviews and approves |
| Model type | Static PLS model, deterministic, fixed after approval | LLM with tools, non-deterministic text |
| Who decides | Process scientist reads the value and the drift flag | Investigator and QA approver |
| GxP impact | Medium (in-process). High if later used for release | Set by a written criticality assessment (decisions influenced, severity of a wrong draft, detectability). The deviation record is in Veeva; the App records acceptance of an AI draft only |
| GAMP category | Configured product plus custom model code (category 4/5 mix, to confirm) | Custom application on platform services (category 5 for the glue, platform is category 4 or 1) |
| Annex 22 position | Within the intended scope of static models if used in a critical application | Outside critical use by design. Human reviews every output |
| Part 11 / Annex 11 relevance | Audit trail of model version and prediction, access control | Approval app: unique identification, authority checks, audit trail, retention. Electronic signature applied in the QMS (decision pending). If signed in the App, 11.50, 11.70, 11.100, 11.200, 11.300 and Annex 11 clause 14 apply in full |

## What is validated
### Soft sensor (static model)
The model is treated like a calibration. Evidence focuses on the data, the fixed model and the monitor.
- Intended use statement and risk assessment.
- Data: source, selection, split rationale, representativeness, reference method uncertainty.
- Training and test data kept apart. Test data is independent of data used to choose preprocessing and components.
- Acceptance criteria set before testing (RMSEP, R2, bias, range).
- Performance on a held-out set, with a statement on range and limits of use.
- Drift monitor limits and what happens when a flag is raised (procedure, not just a chart).
- Calibration transfer procedure and its test.
- Model versioning and traceability: code commit, data version, model version, alias in Unity Catalog.
- Change control: what triggers a re-validation (new instrument, new formulation, new range).
- Periodic review plan.

### Deviation agent (assistive)
Validating the generated text word by word is not possible. We validate the system around it and measure its quality on frozen tests.
- Intended use, with the statement that no output is a record until QA approves.
- Controls tested deterministically: approval gate, no write path other than PENDING, audit table append-only, role-based access, citation check, version filter. These are conventional software tests with expected results.
- Model quality evaluated on a frozen set with a judge calibrated against human QA ratings. This is performance evidence, not proof of correctness.
- Red-team tests for injection and misuse.
- Human oversight: training for reviewers, rule that they must check every citation, sampling of approved reports after go-live.
- Supplier assessment for the LLM provider (hosting region, data use terms, change notices).
- Model version pinning and re-evaluation when the model or prompt changes.
- Monitoring: edit rate by approvers, rejection rate, citation error reports.

## Evidence list
| # | Evidence | Soft sensor | Agent |
|---|---|---|---|
| 1 | Validation plan and risk assessment | x | x |
| 2 | Intended use and user requirements | x | x |
| 3 | Supplier assessment (Databricks, Microsoft, LLM provider) | x | x |
| 4 | Architecture and data flow diagrams | x | x |
| 5 | Data lineage and data integrity assessment (ALCOA+) | x | x |
| 6 | Model or system specification | x | x |
| 7 | Frozen test sets with hashes | x | x |
| 8 | Pre-set acceptance criteria | x | x |
| 9 | Test report on held-out data | x | x |
| 10 | Red-team and security test report | | x |
| 11 | Functional tests of controls (approval gate, audit trail) | | x |
| 12 | Access control and identity configuration record | x | x |
| 13 | Part 11 and Annex 11 gap assessment | | x |
| 14 | Traceability matrix (requirement to test) | x | x |
| 15 | Deployment record, configuration baseline | x | x |
| 16 | Operating procedures, user training records | x | x |
| 17 | Monitoring plan and drift or quality review procedure | x | x |
| 18 | Change control and re-validation triggers | x | x |
| 19 | Validation summary report and release approval | x | x |

## How CSA changes the effort
- Critical thinking first: test the features that can harm quality or data integrity.
- Use scripted tests for high-risk functions (approval gate, audit trail). Use unscripted or exploratory testing, with a short record, for low-risk functions such as UI layout.
- Reuse supplier evidence for platform services (for example vendor certifications such as ISO 27001, SOC 2) instead of repeating it. Still do an assessment.
- Record outcomes in proportion: a screenshot or a short note is enough for low risk.
- Automated tests and CI results count as evidence if the process is controlled.

## Open points to verify
1. Final status and text of Annex 22 and the Annex 11 revision.
2. Whether Helvion treats the soft sensor as a critical application under Annex 22 when used in process control.
3. Helvion's own CSV SOP wording and categories.
4. EU AI Act classification, with counsel.
5. Whether the LLM provider terms satisfy Helvion supplier requirements.
