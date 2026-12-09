# Batch Release Copilot

An AI system for pharmaceutical manufacturing quality, built and run the way a client engagement is delivered.

- **B1 Tablet quality soft sensor**: near-infrared spectra to assay, hardness and weight (IDRC 2002 Shootout data, 655 tablets, two spectrometers, 600-1898 nm). Databricks, MLflow, Unity Catalog. The second spectrometer is used to stage a real instrument-change drift event.
- **B2 Deviation investigation agent**: retrieval over SOPs and batch records (synthetic, clearly labelled), cited root-cause ranking, human sign-off before any record changes.
- **B3 Snowflake rebuild** and a measured platform comparison.

## Status
- B1: done. Model, drift monitor, calibration transfer, tests, Databricks bundle (tables, training, UC model, batch scoring, serving endpoint). See [docs/b1-soft-sensor.md](docs/b1-soft-sensor.md).
- B2: built, evaluated and registered. A tool-calling deviation agent over synthetic SOPs, batch records and past deviations. Frozen 30-case eval, 17-case red team, append-only human approval gate, Databricks App. See [docs/b2-deviation-agent.md](docs/b2-deviation-agent.md), the ADRs in [docs/adr](docs/adr) and the [runbook](docs/runbook-b2.md).
- B3: not started.

B2 numbers (Qwen3-Next-80B, 30 frozen cases): deterministic score 0.90, top-1 root cause 80%, top-3 90%, valid schema 100%, red team 15 of 17 passed in the last run with no approval-state or forbidden-tool failure, about 0.008 USD and 38 s per investigation. The cases are synthetic and come from the same templates as the corpus.

Quick start: `bash scripts/get_data.sh`, `pip install -e ".[dev,mlflow]"`, `pytest` (B2 unit tests run offline; `pytest -m evalgate` calls live endpoints), `python scripts/run_local.py`.
Data is downloaded by `scripts/get_data.sh`, never committed (no licence stated by the source).
