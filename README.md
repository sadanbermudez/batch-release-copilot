# Batch Release Copilot

An AI system for pharmaceutical manufacturing quality, built and run the way a client engagement is delivered.

- **B1 Tablet quality soft sensor**: near-infrared spectra to assay, hardness and weight (IDRC 2002 Shootout data, 655 tablets, two spectrometers, 600-1898 nm). Databricks, MLflow, Unity Catalog. The second spectrometer is used to stage a real instrument-change drift event.
- **B2 Deviation investigation agent**: retrieval over SOPs and batch records (synthetic, clearly labelled), cited root-cause ranking, human sign-off before any record changes.
- **B3 Snowflake rebuild** and a measured platform comparison.

## Status
- B1: done. Model, drift monitor, calibration transfer, tests, Databricks bundle (tables, training, UC model, batch scoring, serving endpoint). See [docs/b1-soft-sensor.md](docs/b1-soft-sensor.md).
- B2, B3: not started.

Quick start: `bash scripts/get_data.sh`, `pip install -e ".[dev,mlflow]"`, `pytest`, `python scripts/run_local.py`.
Data is downloaded by `scripts/get_data.sh`, never committed (no licence stated by the source).
