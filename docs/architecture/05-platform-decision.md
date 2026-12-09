# 05. Platform decision: Databricks vs Snowflake vs Azure AI Foundry

Status: recommendation for the architecture board. Decision owner: client platform lead with the product owner. Inputs: B1 (Databricks), B3a (Snowflake), the SOW assumptions (`docs/consulting/04-sow-wave1.md` on branch `b7-consulting`).

## Question
Where should the wave 1 workloads run: the NIR soft sensor (static ML model, batch plus online scoring, drift monitor) and the deviation agent (LLM with tools, retrieval, approval App), so that later waves (lab agent, discovery models) fit the same platform?

## Recommendation
**Databricks on Azure as the primary platform.** Use Unity Catalog for data, models and grants, MLflow for registry, tracing and evaluation, Model Serving for both workloads. Reach Azure OpenAI or Foundry models as external model endpoints when the eval gate shows they are better for the agent, so the model choice does not force a platform choice.

**Keep the Snowflake path supported for the soft sensor.** B3a showed the same package gives the same numbers there. If part of the client's data lives in Snowflake, score there rather than copy data out.

**Do not choose Azure AI Foundry as the primary platform for this client** unless the conditions in "When the answer flips" hold.

## What B3 measured (the evidence behind the scores)
| Finding | Source |
| --- | --- |
| Same code, same numbers: RMSEP 4.292 and 5.923, predictions equal to a local fit within 3e-12 | `docs/b3-snowflake.md` (branch `b3-snowflake`) |
| Snowflake was simpler for SQL and Python: one role, one warehouse, scoring from SQL in 15 s for 920 spectra | same |
| Snowflake package channel lags pip (2.11 vs 2.12). Conda resolution and pinning cost three failed runs | same, ADR 0006 |
| Snowflake packs the drift monitor into the model version. Databricks B1 kept it as a JSON file beside the model | ADR 0006, B1 limits |
| Snowflake cost was visible per warehouse-hour (about 3 h late) and hard-capped by a resource monitor. Whole B3a: about 0.49 credits | same |
| Databricks gave an online endpoint (created, READY, queried). Snowflake online serving needs Container Services, not tried | B1, B3 |
| Databricks Free Edition: workspace-file tasks failed (S3 403), solved with wheel in a volume | `docs/b1-soft-sensor.md` |
| Cortex AI was not enabled on the Snowflake trial. The agent was not built on Snowflake | B3, `docs/environment.md` |
| The agent, retrieval with version filters, tracing and eval run on Databricks today | B2 code, eval v1 |

These are findings from one small project by one person. They are evidence, not a benchmark.

## Decision matrix
Scores 1 (poor) to 5 (strong) for this client. A score is a judgement based on the evidence column; where it is not measured in this project, the column says so.

| # | Criterion | Weight | Databricks | Snowflake | Azure AI Foundry | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit with client estate and skills (SOW assumes an Azure tenant and a Databricks workspace with UC) | 20% | 5 | 2 | 4 | SOW assumption 4 |
| 2 | ML lifecycle and agent tooling: registry with aliases, tracing, eval harness, agent serving | 15% | 5 | 3 | 4 | B1, B2 built on MLflow; Snowflake registry used in B3a; agent on Snowflake not built; Foundry not tested |
| 3 | Governance across data and models: grants, lineage, models as securables | 15% | 5 | 4 | 3 | UC used in B1/B2; Snowflake role grants used in B3a; Foundry relies on Purview and resource RBAC, not tested |
| 4 | Library freedom and portability of the `brc` package | 10% | 5 | 3 | 5 | B3a channel lag and pinning failures |
| 5 | Online serving for the soft sensor | 10% | 4 | 2 | 4 | B1 endpoint READY; Snowflake Container Services not tried |
| 6 | LLM choice and EU data residency | 10% | 4 | 3 | 5 | Databricks FM APIs plus external models; Cortex not enabled on trial; Foundry is the home of Azure OpenAI. Not measured |
| 7 | Cost visibility and hard caps | 10% | 3 | 5 | 3 | B3a resource monitor and credit history; Free Edition had no per-run figure |
| 8 | Simplicity for a small SQL-first run team | 5% | 3 | 5 | 2 | B3a impression |
| 9 | Exit cost (open formats, portable artefacts) | 5% | 4 | 3 | 3 | Delta and MLflow formats are open; business logic is a plain package on all three |
| | **Weighted score** | 100% | **4.45** | **3.15** | **3.80** | |

## When the answer flips
The scores depend most on criterion 1. Two realistic client profiles change the outcome.

**Profile A: Snowflake-first data estate, SQL-first team, batch scoring is enough.**
Reweight: estate fit 25%, cost caps 15%, simplicity 15%, ML tooling 10%, governance 10%, library 5%, online serving 5%, LLM 10%, exit 5%. Estate fit scores become Databricks 2, Snowflake 5, Foundry 3.
Result: Snowflake 4.15, Databricks 3.45, Foundry 3.30. **Snowflake wins.** Condition: Cortex AI (LLM functions and Cortex Search) must be enabled in the client's region and pass the same frozen agent eval. That is unproven here.

**Profile B: Azure-first, the main need is an LLM assistant integrated with Microsoft 365, no custom ML training.**
Reweight: estate fit 25%, LLM choice 25%, cost caps 15%, ML tooling 10%, governance 10%, library 5%, simplicity 5%, exit 5%, online serving 0%. Estate fit: Foundry 5, Databricks 3, Snowflake 2.
Result: Foundry 4.15, Databricks 3.80, Snowflake 3.25. **Foundry wins.** Condition: the soft sensor and its drift monitor still need a home with versioned models and lineage. Azure ML can do it, but it is a second toolchain to validate.

Other triggers to revisit the decision:
- The client mandates one supplier for all GxP platforms and Databricks fails its supplier assessment.
- The agent needs a model that is only available in one ecosystem and the eval gate shows a material gain.
- Cost caps become a hard requirement from finance. Databricks budgets alert but do not suspend in the same way a Snowflake resource monitor does (to verify on the client's tier).

## Consequences of the recommendation
- One identity and grant model (Entra ID groups mapped to UC) for data, models, endpoints and the App.
- Lock-in is contained by design: model code stays in `src/brc`, data in Delta, models in MLflow format. B3a is the proof that the soft sensor can move.
- Port the B3a improvement back: version the drift monitor inside the model on Databricks.
- Cost governance needs deliberate work on Databricks: budgets, system-table dashboards, AI Gateway rate limits, and plant-hour schedules (see [04-scale-and-cost.md](04-scale-and-cost.md)).
- Snowflake stays in the supported list for scoring next to Snowflake-held data. It is not where the agent runs in wave 1.

## Not tested, and what it would take
| Gap | Effort to close |
| --- | --- |
| Agent on Snowflake Cortex | enable Cortex in region, port tools to Snowpark, re-run frozen eval v1. About 5 to 8 days |
| Agent on Azure AI Foundry | port the tool loop (already OpenAI-compatible in `src/brc/agent/llm.py`), Azure AI Search index with the same version filters, re-run eval. About 5 to 8 days |
| Snowflake online serving | Container Services compute pool for the registry model, latency test. About 2 days plus running cost |
| Databricks paid tier behaviour | identity split, private networking, budgets. Part of wave 1 platform set-up |
