# ADR 0006: Snowflake ML path for the soft sensor

Status: accepted, 2026-12-09

## Context
B1 built the assay soft sensor on Databricks (MLflow, Unity Catalog, serving endpoint). Part of the target market runs on Snowflake. B3a repeats the same workload on a Snowflake trial to see what carries over and what does not. Cortex AI is not enabled on the trial and is not used.

## Decision
- Keep the model code in the `brc` package. Ship it to Snowflake as a zip on a stage and import it in a stored procedure. No model code is rewritten for Snowflake.
- Train inside the warehouse in a Python stored procedure, so the pickled model and the scoring runtime have the same library versions.
- Register in the Snowflake Model Registry as one `CustomModel` that holds the PLS pipeline and the T2/Q drift monitor. One versioned object returns prediction and flags together. On Databricks the monitor sat in a JSON file beside the model; here it is inside the model version.
- Score in batch with `MODEL VERSION ... RUN` from a Snowpark DataFrame and write `CURATED.PREDICTIONS`.
- Store spectra as an `ARRAY` of 650 doubles, one row per spectrum, wavelength axis once.
- Create `BRC_ROLE` with grants per schema purpose, a dedicated `STANDARD` X-Small warehouse and a resource monitor of 3 credits.
- No real-time serving (Snowpark Container Services) in B3a.

## Why
- Same code, same numbers: the check that Snowflake gives the B1 results is a strong test that the port is faithful.
- Training next to the data avoids moving 1310 x 650 values, and avoids a version mismatch between a laptop pickle and the warehouse runtime.
- Drift limits inside the model version cannot drift apart from the model.
- ARRAY keeps the table 5 columns wide and goes straight into Python. A wide table of 650 columns would work but is awkward to query and to evolve.

## Consequences
- The Snowflake package channel lags pip (latest `snowflake-ml-python` there was 2.11 while the client was 2.12). Pin the server-side package version or the registration fails (seen).
- Registry code paths must be a directory, not a zip import. The procedure unpacks the zip first (seen).
- Trial accounts may create `ADAPTIVE` warehouses by default. They ignore size and auto-suspend. Say `WAREHOUSE_TYPE = STANDARD` when a fixed size is a requirement (seen).
- No online endpoint yet. If a low-latency API is needed, the same registry model can be deployed as a service on a compute pool; that costs credits while it runs and was not tried.
- Snowflake-side numbers were compared to B1 at 3 decimals and to a local fit at 3e-12. Retraining policy, alerts and a reference-lab loop remain out of scope.
