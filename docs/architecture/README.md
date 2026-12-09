# Architecture and governance

The architecture and governance layer of the Batch Release Copilot. It is written for a client architecture board: what is built, what is measured, what is decided, and what is still open.

Read in this order: overview, platform decision, then the topic you care about.

## Architecture
| # | Document | Answers |
| --- | --- | --- |
| 00 | [Overview](00-overview.md) | What the system is, C4 context and container views, how B1 to B6 share one platform |
| 01 | [NFRs and SLOs](01-nfr-and-slos.md) | Latency, availability, accuracy floors, freshness, RPO and RTO, and how each is measured |
| 02 | [Environments and promotion](02-environments-and-promotion.md) | Dev, test, prod; catalogs; bundle targets; CI/CD gates; challenger to champion; rollback; GxP change control |
| 03 | [Observability](03-observability.md) | Inference tables, traces, drift monitors, cost per answer, alert routing, dashboards, on-call runbook |
| 04 | [Scale and cost](04-scale-and-cost.md) | Cost model for 50, 500 and 2,000 users across model tiers and platforms; levers |
| 05 | [Platform decision](05-platform-decision.md) | Databricks vs Snowflake vs Azure AI Foundry, weighted matrix, recommendation, when it flips |

## Governance
| Document | Answers |
| --- | --- |
| [Threat model](../governance/threat-model.md) | STRIDE per component, OWASP Top 10 for LLM Applications (2025) mapped to code, residual risks |
| [Data governance](../governance/data-governance.md) | Classification, lineage, access model, retention, personal data, synthetic data policy, data contracts |
| [Model card: soft sensor](../governance/model-card-soft-sensor.md) | Intended use, data, metrics, limits, monitoring, oversight for B1 |
| [System card: deviation agent](../governance/system-card-deviation-agent.md) | Same for B2 |
| [Regulatory mapping](../governance/regulatory-mapping.md) | EU AI Act reasoning per component; GAMP 5, CSA, Part 11, Annex 11, draft Annex 22 mapped to evidence |

## Architecture decision records
ADRs live in `docs/adr/`. Some are still on feature branches and will appear on `master` when those branches merge.

| ADR | Title | Status | Where |
| --- | --- | --- | --- |
| [0001](../adr/0001-pls-before-deep-learning.md) | PLS regression before deep learning | accepted, 2026-12-09 | `master` |
| [0002](../adr/0002-drift-by-hotelling-t2-and-q.md) | Drift detection by Hotelling T2 and Q residual | accepted, 2026-12-09 | `master` |
| [0003](../adr/0003-agent-model-choice.md) | LLM endpoint choice for the deviation agent | accepted | `master` |
| [0004](../adr/0004-human-approval-gate.md) | Human approval gate | accepted, 2026-12-09 | `master` |
| [0005](../adr/0005-retrieval-and-versioned-sops.md) | Retrieval, and versioned SOPs | accepted, 2026-12-09 | `master` |
| [0006](../adr/0006-snowflake-ml-path.md) | Snowflake ML path for the soft sensor | accepted, 2026-12-09 | `master` |
| [0007](../adr/0007-mcp-over-sila.md) | MCP in front of SiLA 2, not instead of it | accepted, 2026-12-09 | merged |
| [0008](../adr/0008-similarity-split.md) | Sequence-similarity-aware splits for the antibody model | accepted | merged |

## ADRs these documents propose
Not written yet. Each is a decision the board should take or delegate.
1. Done as [ADR 0009](../adr/0009-append-only-approval-tables.md): the approval queue is split into a request table and a decision table, both append-only, because Unity Catalog has no INSERT-only privilege ([data-governance.md](../governance/data-governance.md), section 3).
2. Version the drift monitor inside the registered model on Databricks, as B3a does on Snowflake.
3. Promotion by alias: `challenger` set in test, `champion` set only by the release pipeline in prod.
4. Primary platform: Databricks on Azure, external model endpoints for Azure-hosted LLMs, Snowflake supported for scoring ([05-platform-decision.md](05-platform-decision.md)).

## Conventions
- Numbers come from the repo: B1 from `docs/b1-soft-sensor.md`, B3 from `docs/b3-snowflake.md`, B2 from `eval/results/`. Anything not measured says "assumed" or "not done". Numbers in these documents that come from a results file are checked by `scripts/check_docs.py`.
- Prices are cited with the URL fetched, or labelled assumed.
- Regulatory points I am not sure of say "to verify".
- Client and plant names in consulting documents are fictional.
