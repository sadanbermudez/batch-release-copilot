# B3a: the soft sensor on Snowflake

## What
The B1 assay soft sensor (SNV, Savitzky-Golay derivative, PLS, plus the T2/Q drift monitor) rebuilt on a Snowflake trial: data in tables, training in a stored procedure, model in the Model Registry, batch scoring into a table. Same `brc` package as B1. Cortex AI was not used (not enabled on the trial).

Account region AWS eu-west-3. Everything below ran during the December 2026 build sprint, in a few days.

## Result: same numbers as B1
Test split of both instruments, scored in the warehouse by registry model `BRC.ML.TABLET_ASSAY_PLS` (instrument 2 without transfer, as in B1).

| Set | RMSEP | R2 | Bias | Drift flag rate (T2 or Q, 99%) | B1 (local and Databricks) |
| --- | --- | --- | --- | --- | --- |
| test_1 | 4.292 | 0.926 | -0.145 | 5.4% (T2 1.7%, Q 4.3%) | 4.29, 0.926, -0.15, 5.4% |
| test_2 raw | 5.923 | 0.858 | -0.785 | 100% (T2 16.1%, Q 100%) | 5.92, 0.858, -0.78, 100% |

- Chosen by CV in the stored procedure: 5 components, first derivative, window 21, CV RMSE 4.424. Identical to B1.
- Predictions match a local fit of the same code (numpy 2.4.6, scikit-learn 1.9.1) to 3e-12 (max absolute difference over 920 rows).
- Differences from B1: none in the numbers. The one design change is that the drift monitor is part of the registered model version, not a JSON file beside it. B1 states R2 on test_2 as 0.858 and so do we; R2 here uses the instrument-1 reference mean, which is the same data because the tablets are the same.
- PDS and slope/bias were not repeated (B1 ran them locally only).

## Objects
| Object | Purpose |
| --- | --- |
| `BRC_ROLE` | Owns only the project objects. Usage on `BRC_WH` and database; create-rights per schema by purpose (RAW: table, stage; CURATED: table, view, dynamic table; ML: procedure, function, stage, model, Streamlit). Imported privileges on `SNOWFLAKE` for the cost report, read only. |
| `BRC_WH` | STANDARD, X-Small, auto-suspend 60 s, attached to `BRC_MONITOR`. |
| `BRC_MONITOR` | 3 credits per month; notify at 50% and 80%, suspend at 100%, suspend immediately at 110%. |
| `BRC.RAW.SPECTRA` | 1310 rows: tablet_id, instrument, split, `spectrum` ARRAY of 650 doubles, loaded_at. |
| `BRC.RAW.WAVELENGTHS` | 650 rows, the axis once. All 6 blocks share the same axis (asserted at load). |
| `BRC.RAW.REFERENCE` | 655 rows: weight, hardness, assay per tablet. |
| `BRC.CURATED.SPECTRA_QC` (view) | Keeps spectra with 650 values and no nulls. |
| `BRC.CURATED.TABLET_DATASET` (dynamic table) | Spectra joined to reference values, target lag 1 day. Suspended after the build so it cannot refresh. |
| `BRC.ML.CODE` (stage) | `brc.zip`, the package. |
| `BRC.ML.TRAIN_TABLET_ASSAY` (procedure) | Trains, builds the drift monitor, logs the model. |
| `BRC.ML.TABLET_ASSAY_PLS` (model) | Versions V1 (adaptive warehouse) and V2 (standard warehouse), default V2. Metrics cv_rmse and n_components stored on the version. |
| `BRC.CURATED.PREDICTIONS` | 920 rows: reference, prediction, T2, Q, four flags, drift_flag_99, model name and version, scored_at. |
| `BRC.ML.BRC_DASHBOARD` (Streamlit) | Created. Not opened in a browser, so not seen rendering. |

Why ARRAY for spectra: one row per spectrum, table stays 5 columns wide, the array goes straight into Python, and a spectrometer with a different number of points needs no schema change. The cost is that SQL cannot filter on one wavelength without indexing (`spectrum[100]`).

Files: `snowflake/setup.sql` (run as ACCOUNTADMIN), `load.py`, `curated.sql`, `train.py`, `score.py`, `streamlit/streamlit_app.py`, `run_sql.py`, `conn.py`. Credentials come from a TOML file outside git (`BRC_SNOWFLAKE_TOML`).

Reproduce: `python snowflake/run_sql.py snowflake/setup.sql --admin`, `python snowflake/load.py <mat file>`, `python snowflake/run_sql.py snowflake/curated.sql`, `python snowflake/train.py V1`, `python snowflake/score.py V1`.

## Timings (wall clock, X-Small)
| Step | Time |
| --- | --- |
| Train, 60 configurations x 5 folds = 300 CV fits, register (procedure runtime, V2 standard warehouse) | 43 s end to end including the client round trip; query itself 55 s on V1 (adaptive warehouse, includes a cold package install) |
| Batch score 920 spectra into the table (`MODEL VERSION RUN`) | 15 s (V2); 13 s (V1) |
| Dynamic table build, 1310 rows | 2 to 3 s |

First V1 training took over a minute to start because Snowflake resolves and caches the conda environment.

## Credits used
From `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` (hourly, about 3 h latency, so the last runs may be missing):
- `BRC_WH`: 0.344 credits
- `COMPUTE_WH` (setup and exploration, and my own admin queries): about 0.12
- Cloud services and others: about 0.025
- Total for the day: about 0.49 credits, against a monitor quota of 3. Warehouses were suspended at the end. No Cortex, no Container Services.

Caveat: `BRC_WH` was created twice (first adaptive, then standard), and the usage row does not split them.

## Failures and surprises (all fixed)
1. `GRANT USAGE ON SCHEMA a, b, c` is not valid; one grant per schema.
2. User login name contains `@`, so `GRANT ROLE ... TO USER` needs the quoted name. `run_sql.py` substitutes it.
3. `ARRAY_CONTAINS(NULL::VARIANT, arr)` returns NULL, which silently filtered every row out of the QC view. Replaced by `ARRAY_SIZE(ARRAY_COMPACT(arr)) = ARRAY_SIZE(arr)`. This was found because the dynamic table was empty, not by an error.
4. Snowpark reads type hints, so `from __future__ import annotations` breaks procedure registration.
5. Snowpark pins the client's package version in the server environment: client `snowflake-ml-python` 2.12 does not exist on the Snowflake channel (latest 2.11). Pinned `==2.11.0`.
6. The registry copies code from a directory; a zip import path failed. The procedure extracts the zip first.
7. `CREATE WAREHOUSE` produced an `ADAPTIVE` warehouse (size and auto-suspend shown as none, `ALTER WAREHOUSE SUSPEND` rejected). Recreated with `WAREHOUSE_TYPE = STANDARD` to match the X-Small, 60 s requirement, then retrained (V2) and rescored. Numbers did not change.
8. `INFORMATION_SCHEMA.WAREHOUSE_METERING_HISTORY` was not available; used ACCOUNT_USAGE instead.

## Not done or not verified
- Streamlit app: object created, never opened in a browser. Written against `get_active_session`. Treat as untested UI.
- No real-time serving. Snowpark Container Services needs a compute pool that bills while it runs; skipped to keep spend small.
- PDS and slope/bias not ported. No CI job for the Snowflake path. Single CV seed, as in B1.
- Model version V1 is kept in the registry for the record. Nothing was deleted.
- Local environment note: installing `snowflake-ml-python` into the shared project venv changed pandas from 3.1.2 to 2.3.3. The 12 B1 tests were not rerun by me after that.

## Databricks vs Snowflake for this workload (first pass, one small project, one person)
| Topic | Databricks (B1, Free Edition) | Snowflake (B3a, trial) |
| --- | --- | --- |
| Where code runs | Serverless notebook jobs, wheel in a UC volume | Python stored procedure in the warehouse, zip on a stage |
| Developer loop | Notebooks and bundles; workspace-file tasks failed on Free Edition (S3 403) | Plain Python scripts plus Snowpark; no UI needed. Package channel lag and conda resolution cost me three failed runs of about a minute each |
| Library freedom | pip, any version | Snowflake channel only (versions lag; pip via external access is a separate setup) |
| Data layout | Delta tables bronze, silver, gold | Tables and a dynamic table; ARRAY column for spectra |
| Model registry | MLflow in Unity Catalog, aliases (`champion`) | Model Registry object in a schema, versions, default version, metrics, SQL-callable |
| Custom logic with model | Monitor was a JSON file next to the model | Monitor packed into the model version (CustomModel + code_paths) |
| Batch scoring | Notebook job reading the UC model | `MODEL VERSION RUN` from SQL or Snowpark, 15 s for 920 rows |
| Online serving | Model Serving endpoint created, scale to zero, queried | Container Services deployment possible, not tried |
| Governance | Unity Catalog grants, lineage | Role-based grants as in `setup.sql`, schema-level, model as a securable object; resource monitor for cost |
| Cost visibility | Free Edition: no per-run credit figure | Credits per warehouse per hour, about 3 h late; hard stop via resource monitor |
| Cost seen | not metered | about 0.5 credits for the whole project |
| UI work | Not part of B1 | Streamlit object created; not verified |

Reading this honestly: on this small workload both platforms do the job and give the same numbers. Snowflake was simpler for a SQL-and-Python team (everything in one role, one warehouse, scoring from SQL); Databricks gave more freedom with libraries and a more familiar notebook flow. These are impressions from one project, not a benchmark.
