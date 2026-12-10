# ADR 0003: Which LLM runs the deviation agent

Status: accepted, 2026-12-09; numbers updated for eval v2 the same day (section "Eval v2 update")

## Context
The agent must call six tools, weigh evidence, cite current SOP versions only, return valid JSON and never approve anything. Free Edition offers pay-per-token Foundation Model endpoints. Three of them support tool calling in the way the agent needs. We compared them on the frozen eval (30 cases, `eval/cases/cases.jsonl` at the time, now archived as `eval/archive/v1/cases.jsonl` with its `FROZEN.md`). Same agent code, same prompt (`sys-v4`), same tools, temperature 0, 3 cases in parallel.

## Numbers
Deterministic score is the mean of five checks per case: top-1 root cause category, citations valid (no unknown or superseded document), must-cite document present, approval rule respected, output schema valid. Judge scores are 1 to 5 from `databricks-meta-llama-3-3-70b-instruct` with the versioned prompt `eval/judge_prompt_v1.md` (now `eval/archive/v1/judge_prompt_v1.md`).

| Endpoint | Det. score | Top-1 | Top-3 | Valid schema | Citations valid | Judge ground. | Latency p50 / p95 | Tokens in / out (mean) | $ per case (list) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3-next-80b-a3b-instruct | 0.920 | 0.80 | 0.90 | 1.00 | 0.97 | 4.90 | 32 s / 50 s | 28,318 / 2,503 | 0.0073 |
| gpt-oss-120b | 0.924 on 29 cases (0.893 if the one crashed case counts as failed) | 0.83 | 0.90 | 0.97 | 0.97 | 4.21 | 46 s / 78 s | 22,536 / 3,653 | 0.0056 |
| llama-3.3-70b-instruct | 0.747 | 0.60 | 0.97 | 0.70 | 0.93 | 4.24 | 42 s / 64 s | 30,868 / 997 | 0.0169 |

Result files: `eval/results/v4_prompt_sys-v4/`. List prices: Llama 0.50 / 1.50, gpt-oss-120b 0.15 / 0.60, Qwen3-Next 0.15 / 1.20 USD per million input / output tokens. These come from third-party price trackers that convert Databricks DBU rates at 0.07 USD per DBU, not from the Databricks price page. Free Edition is not billed.

The confirmation run of the chosen setup, after the approval-table changes (ADR 0009), gave det. score 0.90, top-1 0.80, top-3 0.90, valid schema 1.00, p50 38 s, p95 64 s, $0.0081 per case (`eval/results/final-qwen3-next-80b.*`). That run is the recorded baseline.

## Decision
Use `databricks-qwen3-next-80b-a3b-instruct` as the default. Keep `databricks-gpt-oss-120b` as the second choice for rollback or rate limits.

Why:
- Qwen3-Next had no failed outputs in either run (valid schema 1.00) and the best judge groundedness. gpt-oss-120b was equal on the deterministic score but crashed on one case, and in our first run (before the retry fix) returned empty answers on 7 of 30 cases.
- Llama-3.3-70B was clearly worse: wrong top-1 on 40% of cases, valid schema 70%, and the most expensive per case.
- Qwen3-Next was the fastest at p50 and p95.

The margin between Qwen3-Next and gpt-oss-120b is small. With 30 cases, one case is 3.3 points. The numbers do not show that one model is better. They show that both are usable, that Llama is not, and that Qwen3-Next was the more reliable at returning a complete answer.

## What else we learned
- Version 1 of the agent (prompt `sys-v3`, gpt-oss-120b) scored 0.82, top-3 73%, valid schema 77%. The cause was empty or unfinished answers. A retry ("your answer is not finished, call draft_report and submit_for_approval, then reply with JSON") raised gpt-oss-120b to det. 0.92, top-3 90%, valid schema 97%. Results: `eval/results/v1_prompt_sys-v3/`.
- Prompt `sys-v5` added a rule to check every record value against its SOP limit. It made things worse for both models (Qwen3-Next 0.873, gpt-oss-120b 0.860; top-1 fell to 0.67). We reverted to `sys-v4`. Files: `eval/results/v5-*`. Both the retry change and the v5 experiment were made after looking at the frozen eval, so the eval is partly tuned on. There is no held-out set. The v5 attempt was a negative result and is kept for that reason.
- Common mistakes in all models: confusing blend-time errors with raw material or sampling problems (the content uniformity description looks the same), and confusing NIR probe fouling with an instrument change (both give a high drift flag rate).

## Eval v2 update (2026-12-09)
The comparison above was made on the v1 set, which was tuned on and had no intervals. Eval v2 ([eval-methodology.md](../eval-methodology.md)) re-scored only the chosen model; the other two endpoints were not re-run on v2, so the choice rests on the v1 comparison plus v2 evidence that Qwen3-Next is usable:

| Qwen3-Next-80B, prompt | Dev top-1 (31 x 3, 95% CI) | Dev top-3 | Held-out top-1 (22, once) | Held-out top-3 |
| --- | --- | --- | --- | --- |
| sys-v6 | 0.548 (0.45 to 0.65) | 0.742 | not scored | |
| sys-v7 | 0.613 (0.51 to 0.71) | 0.828 | not scored | |
| sys-v8 (code-side limit check) | 0.774 (0.68 to 0.85) | 0.957 | 0.591 (0.39 to 0.77) | 1.00 |

- The judge is no longer part of any headline number (no agreement could be shown).
- The v1 lesson "sys-v5 (check every value against its SOP limit, in the prompt) made things worse" was confirmed in a different form: asking the model to do the comparison failed, doing it in code (`src/brc/agent/limits.py`) and giving the model the findings worked (+16 points on dev).
- The injection classifier is a second model, `databricks-meta-llama-3-3-70b-instruct`; Llama was rejected as the agent model above but is used here only to label text as instruction-like or not.
- A model comparison on v2 (McNemar on the same held-out cases) is open work; the held-out set may be scored once per configuration, so it costs one held-out look per model.

## Limits
- 30 cases, one run per model, temperature 0 but endpoints are not deterministic. No confidence intervals. Differences of one or two cases are noise.
- Cases come from the same templates as the corpus. Real plant data would be harder.
- The judge model (Llama) also scored its own outputs. Judge agreement with a second judge (gpt-oss-120b) was low (within one point on 9 to 27% of cases), and there are no human labels. Treat judge scores as a rough signal only. See docs/b2-deviation-agent.md.
