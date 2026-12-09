# 01. Discovery brief

Fictional client, created for demonstration. Client: Helvion Pharma.

## Purpose
This brief prepares a two-day discovery workshop. It states what we assume, who we need in the room, and what we must learn before we commit to a scope. Everything about Helvion below is an assumption to be confirmed.

## Client context (assumed)
- Mid-size pharmaceutical company. Three oral solid dose plants (tablets and capsules).
- Cloud: Azure. Data platform: Databricks. Quality system: Veeva QMS. Laboratory: a LIMS (product to be confirmed) plus chromatography and NIR instruments.
- Leadership wants AI in quality and manufacturing, but has no validated AI product in production yet.
- Regulators: Swissmedic, EMA and FDA inspect the sites. The company follows EU GMP including Annex 11 and, for US supply, 21 CFR Part 11.

## Stakeholders
| Role | Interest | What we need from them |
|---|---|---|
| Sponsor: VP Manufacturing and Quality | Business case, risk | Priorities, budget, decisions at steering meetings |
| Head of QA | Deviation backlog, inspection risk | Deviation process, who may approve what |
| Head of QC / lab manager | LIMS, instruments, OOS | Access to instrument and reference data |
| Plant managers (3) | Throughput, yield | Process data, shift reality |
| Process scientists / PAT lead | NIR and process models | Spectra, reference methods, model history |
| CSV / validation lead | Computerised system validation | Validation SOPs, risk classes, templates |
| IT / data platform lead | Databricks, Azure, security | Workspace access, network, identity |
| Information security | Data protection, LLM use | Approved model endpoints, data classes |
| Data protection officer | Personal data in records | Rules for names in deviation text |
| Works council or employee representative (if any) | Monitoring and automation | Early notice of what is monitored |

## Likely pains (hypotheses)
1. Deviation investigations take weeks. Investigators search SOPs and past cases by hand.
2. Tablet assay waits for lab results. Some off-spec batches are found late.
3. Past model or analytics pilots stalled before production, with no clear path through validation.
4. Data sits in LIMS, MES, Veeva and paper. Few joins exist.
5. Instrument changes and replacements break models, and nobody notices until a result looks wrong.
6. Staff worry that AI will make decisions that quality staff must own.

## What success looks like (to be confirmed)
- One use case in production within 6 months, validated, used daily.
- Investigation lead time down by a target the client sets (we propose measuring first, then setting it).
- A repeatable path: use case, risk class, validation, deployment, monitoring.

## Workshop agenda (2 days)
**Day 1: Understand and map**
| Time | Session | Output |
|---|---|---|
| 09:00 | Welcome, goals, ground rules | Shared goals |
| 09:30 | Business and quality strategy, regulators, audits | Constraints list |
| 10:30 | Walk-through of a real deviation, start to close | Process map with delays |
| 13:00 | Walk-through of a tablet batch: process, PAT, lab release | Data and decision map |
| 14:30 | Data landscape: Databricks, LIMS, MES, Veeva, instruments | System and data inventory |
| 16:00 | Security, identity and LLM policy | Allowed model and data list |
| 16:45 | Day 1 recap | Open questions |

**Day 2: Prioritise and decide**
| Time | Session | Output |
|---|---|---|
| 09:00 | Use case long list (we bring 40) and re-scoring | Scores agreed by the group |
| 10:30 | Risk class and validation view of the top candidates | GxP class per candidate |
| 11:30 | Live demo: soft sensor and drift monitor on public data | Reaction, feedback |
| 13:00 | Team, roles, ways of working, change management | Named owners |
| 14:30 | Wave 1 scope, success measures, constraints | Draft scope |
| 15:45 | Decisions and next steps | Decision log, 2-week plan |

## Questions to answer in the workshop
**Data**
- Where do spectra, reference assays and batch records live? Who owns them? Can we get a read-only extract?
- How many tablets or batches have both an NIR spectrum and a reference assay? Which instruments and when were they replaced?
- How many closed deviations exist in Veeva, since when, and in what text quality? Can they be exported with root cause codes?
- Which SOP versions are in force, and is there an effective-date history?

**Process and decisions**
- Who approves a deviation report? Which fields are mandatory?
- What decisions would a soft sensor feed: monitoring only, or release?
- What is the current deviation lead time by class (minor, major, critical)?

**Validation and compliance**
- Is there a CSV policy that refers to GAMP 5 or CSA? Who signs?
- Has the company assessed EU AI Act exposure or Annex 22?
- What is the rule for using external LLM APIs with GxP data?

**Platform and security**
- Is Unity Catalog in use? Which workspaces, which regions?
- Are private endpoints in place? Which Azure OpenAI or other model endpoints are approved?
- How are service identities and secrets managed?

**People and change**
- Who will use the tools daily, and what do they worry about?
- Who will own the model after the project ends?

## Inputs we ask for before day 1
Org chart, deviation SOP, CSV SOP, one anonymised closed deviation, system landscape diagram, sample spectra and reference data, current security policy for AI.

## After the workshop
Within one week: workshop report, scored portfolio, wave 1 scope proposal, risk register. See documents 02 to 05.
