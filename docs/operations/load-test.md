# Load test, 2026-12-09

Measured with `scripts/load_test.py` against the two deployed Databricks serving endpoints (Free Edition, scale to zero), from a laptop in Spain over the public internet through the Databricks SDK. Latencies are client-side wall time per request, so they include network, authentication and queueing. Quotas are small, so the test is deliberately light: it checks the shape of the latency, not capacity.

## B1: `brc-tablet-assay` (PLS soft sensor, CPU, Small)
50 requests at concurrency 5, each one real instrument-1 test spectrum (650 wavelengths), sent after one separate first request.

| | Result |
| --- | --- |
| Cold start (first request, endpoint scaled to zero) | **133.8 s**, then HTTP 200 |
| Warm requests | 50, **0 errors** |
| p50 | **0.074 s** |
| p95 | **0.868 s** |
| mean / min / max | 0.148 s / 0.063 s / 0.959 s |
| Wall time, warm batch | 1.53 s (about 33 requests per second at concurrency 5) |

Reading: warm scoring is fast. The gap between p50 (0.07 s) and p95 (0.87 s) is a handful of slow requests at the start of the warm batch, probably connection and authentication setup of the five worker threads; I did not separate it further. With only 50 samples the p95 is the 48th value, so it is driven by two or three requests. The cold start of about 2 minutes matters for the design: a scale-to-zero endpoint cannot serve an interactive shop-floor request after idle time, which is why the architecture scores in batch and keeps the endpoint for demos and low-rate use ([04-scale-and-cost.md](../architecture/04-scale-and-cost.md)).

## B2: `brc-deviation-agent` (tool-calling LLM agent, Qwen3-Next-80B behind it)
5 sequential calls, one investigation prompt each (five different batch IDs and alarm types). Sequential on purpose: each call makes several LLM and SQL round trips and costs tokens.

| Call | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| Seconds | 92.4 | 42.8 | 23.5 | 26.7 | 25.9 |

| | All 5 | Calls 2 to 5 (warm) |
| --- | --- | --- |
| Errors | 0 | 0 |
| p50 | **26.7 s** | **26.3 s** |
| p95 | **82.5 s** | **40.4 s** |
| mean | 42.3 s | 29.7 s |

Reading: call 1 includes the endpoint waking up, so I report it separately; I did not capture a separate cold-start measurement for this endpoint. Warm, an investigation takes about 25 to 45 s, in line with the 38 s per investigation recorded in the B2 eval. With n = 5 the p95 is an interpolation between the two slowest calls and should be read as "the slowest call", not as a tail estimate. I did not read token usage from these calls, so I do not state a cost for this run; the eval recorded about 0.008 USD per investigation.

## Limits of this test
- Single client, single region, one day, no saturation test: I did not look for the point where latency degrades or requests are rejected.
- B1 concurrency 5 only. Free Edition quotas make a harder test inappropriate.
- Latencies are from the client, so server-side time is smaller by the network round trip.
- Reproduce with `python scripts/load_test.py b1 --n 50 --concurrency 5` and `python scripts/load_test.py b2 --n 5` (Databricks CLI profile `brc`, first request may take minutes).
