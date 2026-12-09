# 03. Roadmap: three waves over 12 months

Fictional client, created for demonstration. Client: Helvion Pharma.

## Overview
| Wave | Months | Theme | Use cases (IDs from document 02) |
|---|---|---|---|
| 1 | 1-3 (12 weeks) | Prove value, build the validated path | M1 soft sensor, Q1 deviation agent |
| 2 | 4-8 | Scale to more plants and quality use cases | M7 batch monitoring, Q4 OOS/OOT, Q3 batch record review pilot, Q5 SOP Q&A, L7 transfer across sites |
| 3 | 9-12 | Lab and knowledge, harder cases | L1 lab agent pilot, R7 knowledge assistant, Q3 scale-up, D1 antibody developability pilot |

The months are a plan, not a promise. Gates decide, not the calendar.

## Wave 1 (months 1-3)
- **Goal:** two use cases working in one plant, validated to the agreed level, with owners at Helvion.
- **Work:** Unity Catalog and workspace set-up, data ingestion for spectra and deviations, soft sensor and drift monitor, deviation agent with approval gate, evaluation harness, validation pack, training.
- **Detail:** see [04-sow-wave1.md](04-sow-wave1.md).

## Wave 2 (months 4-8)
- **Goal:** reuse the platform and the validation path for 3 to 4 more use cases and roll wave 1 to all three plants.
- **Work:** second and third plant onboarding, retraining and calibration transfer procedures, OOS/OOT trend detection on LIMS data, batch record review pilot in one plant, SOP Q&A on the same index as the deviation agent, monitoring dashboards, first model review cycle.

## Wave 3 (months 9-12)
- **Goal:** extend into the lab and into knowledge work, where integration risk is higher.
- **Work:** lab agent pilot on one instrument family, enterprise knowledge assistant with per-document permissions, antibody developability pilot with research, handover to Helvion run team.

## Gates
| Gate | When | Passes if | Decided by |
|---|---|---|---|
| G0 Go for wave 1 | End of discovery | Scope signed, data access granted, named owners | Sponsor |
| G1 Data ready | Week 3 | Spectra with reference assays and 3 years of closed deviations available in the platform | Steering committee |
| G2 Model gate | Week 8 | Soft sensor meets frozen thresholds on held-out data. Agent meets frozen eval thresholds | QA lead and project lead |
| G3 Validation release | Week 12 | Validation pack approved, no open critical findings | Head of QA, CSV lead |
| G4 Go for wave 2 | Week 12 | Wave 1 used in the plant for 4 weeks without critical incident, business case still holds | Sponsor |
| G5 Go for wave 3 | Month 8 | Wave 2 targets met, run team staffed, platform cost within budget | Steering committee |

## Team shape
| Role | Wave 1 | Wave 2 | Wave 3 |
|---|---|---|---|
| Engagement lead (partner side) | 0.2 | 0.2 | 0.2 |
| Principal AI engineer | 1.0 | 1.0 | 1.0 |
| Data engineer | 1.0 | 1.0 | 0.5 |
| ML engineer / data scientist | 1.0 | 1.5 | 1.5 |
| Validation / quality consultant | 0.5 | 0.5 | 0.5 |
| Change and training lead | 0.2 | 0.4 | 0.3 |
| Helvion product owner | 0.3 | 0.3 | 0.3 |
| Helvion SMEs (QA, PAT, QC) | 0.5 | 0.8 | 0.8 |
| Helvion platform engineer | 0.3 | 0.3 | 0.2 |

Numbers are full-time equivalents and are planning assumptions. Helvion capacity is the usual constraint, not ours.

## Dependencies
- Databricks workspace with Unity Catalog, Vector Search and model serving enabled in the Azure region Helvion uses.
- Read access to LIMS spectra and reference results, and to closed deviations in Veeva (export or API).
- Approved LLM endpoint (for example Azure OpenAI through a private endpoint) for the agent.
- A CSV lead who can review the validation plan in week 2.
- Reference lab capacity for new assays when drift is found.
- Wave 2 depends on wave 1 index and monitoring components. Wave 3 knowledge assistant depends on a document inventory and permission mapping, which starts in wave 2.

## Risks to the plan
See [05-risk-register.md](05-risk-register.md). The main ones: data access delay, validation scope creep, and low adoption by investigators.
