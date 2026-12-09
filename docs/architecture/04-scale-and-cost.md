# 04. Scale and cost

Status: cost model for planning. Every price is either cited with the URL that was fetched on 2026-12-09, or labelled **assumed**. Replace assumed prices with the client's negotiated rates before any budget decision. Cloud consumption is outside the consulting fee (SOW section 3).

## Price sources
| Price | Value | Source |
| --- | --- | --- |
| Databricks pay-per-token, `gpt-oss-20b` | 1.000 DBU in / 4.286 DBU out per 1M tokens, about USD 0.07 / 0.30 | <https://www.databricks.com/product/pricing/foundation-model-serving>, fetched 2026-12-09, base region, USD 0.07 per DBU as stated on the page |
| Databricks pay-per-token, `gpt-oss-120b` | 2.143 / 8.571 DBU, about USD 0.15 / 0.60 | same page |
| Databricks pay-per-token, `llama-3.3-70b`, `llama-4-maverick` | 7.143 / 21.429 DBU, about USD 0.50 / 1.50 | same page |
| Databricks GTE embeddings | 1.857 DBU per 1M tokens, about USD 0.13 | same page |
| Frontier proprietary model tier | USD 3.00 in / 15.00 out per 1M tokens | **assumed**, typical of large frontier models in 2025-2026; verify per provider |
| Azure OpenAI per-token prices | not obtained | <https://azure.microsoft.com/en-us/pricing/details/cognitive-services/openai-service/> was fetched, but price cells rendered empty. Use the Azure calculator |
| Snowflake credit price | USD 3.00 per credit | **assumed** (Enterprise edition, varies by region and contract) |
| Snowflake X-Small warehouse | 1 credit per hour, per-second billing with a 60 s minimum on resume | Snowflake documentation, not fetched in this session; treat as **to verify** |
| Fixed Databricks components (Vector Search unit, App, SQL warehouse, CPU serving) | see A1 to A5 below | **assumed** placeholders |

The page notes that some models are priced per region and that a 10% uplift applies to certain models under data residency. For an EU client, check the EU region price list.

## Workload assumptions
| Symbol | Meaning | Value | Basis |
| --- | --- | --- | --- |
| U | active users (investigators and QA reviewers) | 50, 500, 2,000 | scenarios |
| r | agent runs per user per working day | 3 | **assumed**, includes re-runs and follow-ups |
| d | working days per month | 21 | assumed |
| N | runs per month = U x r x d | 3,150 / 31,500 / 126,000 | derived |
| T_in | input tokens per run | 30,820 | **measured**, development set, Qwen3-Next-80B, sys-v4, mean of 30 cases |
| T_out | output tokens per run | 2,870 | **measured**, same run |

Why input tokens dominate: the agent loop re-sends the whole conversation, including tool results, at every step (`investigate()` in `src/brc/agent/agent.py`). Several LLM calls with growing context add up to about 31k input tokens.

The token profile is from one model. Other models produce different token counts: a model that writes less but reasons in more steps can cost more than the per-token price suggests. Re-measure per model with the frozen eval. Only the tier M row below is measured, and its cost is tokens only. The others apply list or assumed prices to the measured profile.

## LLM token cost
Per run: `C_run = T_in x P_in + T_out x P_out`. Per month: `C_llm = N x C_run`.

| Tier | Model (example) | P_in / P_out per 1M | C_run (USD) | 50 users | 500 users | 2,000 users |
| --- | --- | --- | --- | --- | --- | --- |
| S | gpt-oss-20b | 0.07 / 0.30 | 0.0030 | 10 | 95 | 381 |
| M | Qwen3-Next-80B (measured run, price as used by the eval) | see `eval/run_eval.py` | 0.0081 | 25 | 254 | 1,017 |
| L | llama-3.3-70b | 0.50 / 1.50 | 0.0197 | 62 | 621 | 2,485 |
| XL | frontier proprietary (**assumed** price) | 3.00 / 15.00 | 0.1355 | 427 | 4,268 | 17,073 |

Monthly USD, rounded. Quality is not the same across tiers. Tier S has not been evaluated. The choice of tier is made by the eval gate, then by cost.

Other token costs, per month:
- Query embeddings: about 4 searches per run x about 30 tokens = 120 tokens per run. At USD 0.13 per 1M this is under USD 0.02 a month even at 2,000 users. Negligible.
- Corpus re-embedding: 107 chunks in the demo. Real corpus (assumed 50,000 chunks x 500 tokens = 25M tokens) costs about USD 3 per full rebuild.
- Release evals: one frozen eval run is 30 investigations plus judge calls, under USD 1 on tier M. Monthly provider-drift re-runs add a few dollars.
- Online judge sample (5% of runs, judge about 10k tokens in, 300 out on tier L): about USD 0.0055 per judged run, so USD 1 / 9 / 34 per month across the three scenarios.

## Fixed platform cost (the part that dominates at low volume)
`C_fixed = A1 x h_vs + A2 x h_app + A3 x h_wh + A4 x h_ep_agent + A5 x h_ep_ss`

| Symbol | Component | Assumed price | Hours per month assumed (50 / 500 / 2,000 users) |
| --- | --- | --- | --- |
| A1 | Vector Search endpoint, per unit-hour | USD 0.30 (**assumed**) | 730 x 1 unit / 730 x 2 / 730 x 4 |
| A2 | Databricks App compute, per hour | USD 0.40 (**assumed**) | 730 / 730 x 2 / 730 x 4 (always on for the approval queue) |
| A3 | Serverless SQL warehouse, 2X-Small, per hour | USD 2.80 (**assumed**) | 84 / 336 / 672 (auto-stop; active hours grow with users) |
| A4 | CPU serving for the agent orchestrator, per hour | USD 0.30 (**assumed**) | 336 / 672 / 1,460 (plant hours, more concurrency at scale) |
| A5 | CPU serving for the soft sensor, per hour | USD 0.30 (**assumed**) | 168 / 168 / 336 (scale to zero outside use) |

| Scenario | C_fixed (USD/month, assumed prices) | C_llm tier M | Total | LLM share |
| --- | --- | --- | --- | --- |
| 50 users | 219 + 292 + 235 + 101 + 50 = about 900 | 25 | about 925 | 3% |
| 500 users | 438 + 584 + 941 + 202 + 50 = about 2,215 | 254 | about 2,470 | 10% |
| 2,000 users | 876 + 1,168 + 1,882 + 438 + 101 = about 4,465 | 1,017 | about 5,480 | 19% |

With tier XL the LLM share becomes about 32%, 66% and 79%.

What this says, with the caveat that fixed prices are assumed:
- On mid-size open models, token spend is a small part of the bill. Always-on components (index, App, warehouse) dominate. Optimise those first: auto-stop, plant-hour schedules, one shared warehouse.
- Model choice matters for cost only at the frontier tier, and then mostly above a few hundred users.
- Cost per investigation at 500 users on tier M is about USD 0.078 all-in (2,470 / 31,500), against USD 0.008 in tokens alone, roughly ten times. Report the all-in number.
- Not included: storage, networking, private endpoints, logging retention, Entra ID, the client's existing platform overhead, and staff time.

## Soft sensor cost
- Databricks batch scoring: one serverless job per batch window. Free Edition gives no per-run figure, so the cost is **pending**.
- Snowflake batch scoring (B3a, measured duration): 15 s for 920 spectra on X-Small. With the 60 s auto-suspend the warehouse bills about 75 s per run, about 0.021 credits, about USD 0.06 at the assumed credit price. A whole build-and-train day used about 0.49 credits (measured).
- Online scoring is cheap per call (PLS is a matrix product). The cost is the endpoint's idle time, which is why it scales to zero.

## Platform options for the same workload
| Component | Databricks on Azure | Snowflake | Azure-native (AI Foundry) |
| --- | --- | --- | --- |
| LLM | Foundation Model APIs pay per token (cited above), or external models (Azure OpenAI) behind Model Serving | Cortex AI functions billed in credits per million tokens (**not priced here**; Cortex was not enabled on the B3 trial) | Azure OpenAI / Foundry models, per token or provisioned (prices not obtained) |
| Retrieval | Vector Search (always-on endpoint units) | Cortex Search service (billed while serving; not tried) | Azure AI Search (tier billed per hour) |
| Soft sensor | Model Serving, scale to zero; batch in jobs | Model Registry + `MODEL VERSION RUN` in a warehouse (measured); online needs Container Services, billed while running | Azure ML managed endpoint or a Function |
| Approval App | Databricks App | Streamlit in Snowflake (B3 created one, untested) | App Service or Container Apps |
| Cost controls | budgets and system tables, AI Gateway rate limits | resource monitors with hard suspend (used in B3a, 3 credits) | Azure budgets, Foundry quotas |

Formula per option: `C_total = C_llm(option prices) + sum(component unit price x billed hours) + storage`. The structure is the same on all three. The differences are which components are always on and how hard the spend caps are. Snowflake's resource monitor is the hardest cap seen in this project.

## Levers, in the order to pull them
1. **Schedule always-on components to plant hours** (06:00 to 22:00, working days). Cuts A1 to A4 hours by about half where the service allows it. Largest lever at 50 to 500 users.
2. **Shrink the conversation, not the model.** Tool results are capped at 900 characters (`MAX_TEXT` in `tools.py`) but are re-sent at every step. Summarising earlier tool results after use, or dropping raw search hits once cited, cuts T_in directly. Measure with the frozen eval: a cheaper agent that cites less is not a win.
3. **Prompt caching.** The system prompt and tool specs are a fixed prefix of every call. Where the provider bills cached input lower, this cuts input cost for each step after the first. Check availability per endpoint.
4. **Routing.** Use tier S for refusal and scope checks and for simple batch lookups; escalate to tier M or L for the investigation. Gate the router on the eval like any other model change.
5. **Result cache.** Key on (batch id, request hash, prompt version, corpus version, model version). Re-runs of the same investigation are part of the assumed 3 runs per user per day.
6. **Batch, not online, for evals and back-fills.** No latency need, can use cheaper throughput.
7. **Provisioned throughput only when utilisation is high and steady.** At these volumes pay per token is cheaper. Re-check above about 2,000 users or if a frontier model is chosen.
8. **Hard caps.** Daily budget alert plus a step budget per run (`max_calls = 14` tool calls, `max_steps = 10`, `max_tokens = 3500` per call in the code) bounds the worst case per investigation.

## What would change this model
- Real usage data. The 3 runs per user per day is the largest single assumption.
- A model that needs fewer steps. Steps drive T_in more than the per-token price does.
- Client discounts or committed-use contracts on any platform.
