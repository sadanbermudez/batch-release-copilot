# 02. AI use case portfolio

Fictional client, created for demonstration. Client: Helvion Pharma.

## How the scoring works
- **Value (1-5):** size of the benefit at Helvion scale (3 plants): quality risk avoided, hours saved, batches or revenue protected. 5 is the top fifth of the list. These are workshop-style estimates, not measured. They are to be re-scored with the client in the discovery workshop.
- **Feasibility (1-5):** data readiness, technical risk, integration effort and GxP burden together. 5 means a similar system already works.
- **Score:** value times feasibility, 1 to 25.
- **Data readiness:** High (clean, accessible, labelled), Medium (exists, needs work), Low (missing or unlabelled).
- **GxP risk:** High (output can change a quality decision or a regulated record without independent check), Medium (supports a GxP decision, a person decides), Low (no GxP impact).
- **Route:** Build, Buy or Partner. Buy where vendors ship the capability inside tools Helvion already owns. Partner where a specialist is needed.

The CSV with the same data is [02-use-case-portfolio.csv](02-use-case-portfolio.csv).

## Portfolio (sorted by score)
| ID | Area | Use case | Value | Feas. | Score | Data | GxP risk | Route |
|---|---|---|---|---|---|---|---|---|
| M1 | Manufacturing | NIR soft sensor for tablet assay with drift monitor | 4 | 5 | 20 | Medium | Medium | Build |
| Q1 | Quality | Deviation investigation agent (cited, human sign-off) | 5 | 4 | 20 | Medium | High | Build |
| L7 | Lab | Calibration transfer across NIR instruments | 4 | 4 | 16 | Medium | Medium | Build |
| M7 | Manufacturing | Multivariate batch monitoring (golden batch, MSPC) | 4 | 4 | 16 | Medium | Medium | Build |
| Q4 | Quality | OOS/OOT trend detection in QC results | 4 | 4 | 16 | High | Medium | Build |
| D3 | Discovery | Assay plate QC and dose-response fitting | 3 | 5 | 15 | High | Low | Build |
| Q3 | Quality | Batch record review by exception | 5 | 3 | 15 | Medium | High | Build |
| D1 | Discovery | Antibody developability prediction | 4 | 3 | 12 | Medium | Low | Build |
| D2 | Discovery | Literature triage and data extraction | 3 | 4 | 12 | High | Low | Buy |
| D5 | Discovery | ADMET and molecular property prediction | 4 | 3 | 12 | Medium | Low | Partner |
| D6 | Discovery | Cell culture titre prediction | 4 | 3 | 12 | Medium | Low | Build |
| D7 | Discovery | Experiment design with active learning | 4 | 3 | 12 | Medium | Low | Build |
| L3 | Lab | Stability study trend and shelf-life prediction | 4 | 3 | 12 | Medium | High | Build |
| L4 | Lab | Transcription and entry error checks for LIMS | 3 | 4 | 12 | High | Medium | Build |
| L5 | Lab | Lab scheduling and sample prioritisation | 3 | 4 | 12 | High | Low | Build |
| L6 | Lab | ELN protocol drafting assistant | 3 | 4 | 12 | Medium | Low | Buy |
| M3 | Manufacturing | Blend uniformity and end-point prediction from NIR | 4 | 3 | 12 | Medium | Medium | Build |
| M5 | Manufacturing | Yield and OEE anomaly detection | 3 | 4 | 12 | High | Low | Build |
| M8 | Manufacturing | Visual inspection of tablets and blisters | 4 | 3 | 12 | Low | High | Partner |
| Q5 | Quality | SOP question answering for operators | 3 | 4 | 12 | High | Medium | Build |
| Q6 | Quality | Complaint triage and classification | 3 | 4 | 12 | Medium | Medium | Buy |
| R2 | Regulatory | Regulatory change monitoring | 3 | 4 | 12 | High | Low | Buy |
| R4 | Regulatory | Change control impact assessment | 4 | 3 | 12 | Medium | High | Build |
| R5 | Regulatory | Document comparison for tech transfer | 3 | 4 | 12 | High | Medium | Build |
| R6 | Regulatory | Pharmacovigilance case intake triage | 4 | 3 | 12 | Medium | High | Buy |
| M9 | Manufacturing | Shift handover summaries | 2 | 5 | 10 | High | Low | Buy |
| L2 | Lab | Chromatography integration review assistant | 3 | 3 | 9 | Medium | High | Buy |
| M2 | Manufacturing | Predictive maintenance for tablet presses | 3 | 3 | 9 | Medium | Low | Buy |
| Q2 | Quality | CAPA effectiveness analytics | 3 | 3 | 9 | Medium | Medium | Build |
| Q7 | Quality | Supplier quality risk scoring | 3 | 3 | 9 | Medium | Medium | Partner |
| Q8 | Quality | Environmental monitoring excursion prediction | 3 | 3 | 9 | Medium | Medium | Build |
| Q9 | Quality | Inspection readiness question answering | 3 | 3 | 9 | Medium | Medium | Build |
| R3 | Regulatory | Labelling and artwork consistency check | 3 | 3 | 9 | Medium | High | Buy |
| L1 | Lab | Lab agent orchestrating instruments and LIMS | 4 | 2 | 8 | Low | High | Build |
| L8 | Lab | Reagent and consumable demand forecasting | 2 | 4 | 8 | High | Low | Buy |
| M4 | Manufacturing | Process model (digital twin) for film coating | 4 | 2 | 8 | Low | Medium | Partner |
| M6 | Manufacturing | Energy and utilities optimisation | 2 | 4 | 8 | High | Low | Buy |
| R1 | Regulatory | Clinical study report drafting assistant | 4 | 2 | 8 | Low | High | Partner |
| R7 | Regulatory | Enterprise knowledge assistant over about 2M documents | 4 | 2 | 8 | Low | Medium | Build |
| D4 | Discovery | Target-evidence knowledge graph | 3 | 2 | 6 | Low | Low | Partner |

## Top 5 and why
The score is an input, not the decision. The choice also weighs dependencies and what proves the platform.

| Rank | Use case | Score | Reasoning |
|---|---|---|---|
| 1 | **Q1 Deviation investigation agent** | 20 | Deviations are slow, text-heavy and repeated in every plant. The agent drafts and cites. A person approves. GxP risk is high on paper, but the human gate keeps it assistive. It also builds the document index that Q5 and R7 reuse. |
| 2 | **M1 NIR soft sensor with drift monitor** | 20 | Fast, measurable and low regret. A static model with a drift monitor is easy to validate. The B1 prototype already shows RMSEP 4.29 and a working drift flag, so Helvion can judge the approach on its own data. |
| 3 | **M7 Multivariate batch monitoring** | 16 | Same monitoring pattern as M1 (Hotelling T2 and Q). Adds value at all three plants. Low AI risk, because it is classical statistics. |
| 4 | **Q4 OOS/OOT trend detection** | 16 | LIMS data is structured and accessible. High data readiness. It gives the quality team a fast, visible win in wave 2. |
| 5 | **Q3 Batch record review by exception** | 15 | Highest value of the harder cases. Needs record clean-up, so it starts in wave 2 as a pilot and scales in wave 3. |

Considered and not in the top 5:
- **L7 Calibration transfer** scores 16. It is already inside M1 as a work item (PDS restored RMSEP from 5.92 to <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> in the prototype), so it is not a separate project.
- **D3 Assay plate QC** scores 15 but is a small statistical tool. Do it as a side task.
- **R1 CSR drafting**, **L1 Lab agent** and **R7 Enterprise knowledge assistant** have high value and low feasibility today. They need foundations (structured sources, instrument APIs, permission-aware indexing) that waves 1 and 2 create. They are wave 3 candidates.
- **R6 Pharmacovigilance triage** carries a high regulatory bar. Buy from a safety vendor, do not build.

## Sensitivity
If batch records turn out to be mostly electronic, Q3 feasibility rises from 3 to 4 and its score to 20, tied with Q1 and M1. Q3 would then move into wave 2 as a full project instead of a pilot. If R1 value is raised to 5, its score is still only 10, because feasibility is 2. The wave 1 choice (Q1, M1) holds in both cases, because it is driven by feasibility and by what the later cases need.
