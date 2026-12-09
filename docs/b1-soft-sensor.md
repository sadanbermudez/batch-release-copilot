# B1: Tablet quality soft sensor

## What
A model that predicts tablet **assay** (and hardness) from a near-infrared spectrum, plus a monitor that says when a spectrum no longer looks like the calibration data. The second spectrometer in the dataset stands in for a real instrument change.

## Why
In pharma manufacturing a soft sensor is only useful if it is monitored. A model that is right on the day of calibration and silently wrong after an instrument swap is a quality risk. B1 shows the full loop: train, register, score in batch, detect drift, repair with calibration transfer.

## Data
IDRC 2002 pharmaceutical tablet shootout, 655 tablets, each measured on two spectrometers, 650 points from 600 to 1898 nm. Source: <https://eigenvector.com/resources/data-sets/nir-spectra-of-pharmaceutical-tablets-from-shootout/>. The source states no licence, so the data is not in this repo. `scripts/get_data.sh` downloads it.

Splits as delivered: calibrate 155, validate 40, test 460 tablets.
Assay range: calibrate 152-239 (SD 22.0), validate 188-200 (SD 2.4), test 154-238 (SD 15.8). The validate set is narrow, so R2 on it is meaningless (it is negative). Use RMSEP there.

## Method
1. SNV, then Savitzky-Golay derivative (window and derivative order chosen by CV), then PLS.
2. Components and filter chosen by 5-fold CV on `calibrate_1` only. Chosen for assay: 5 components, first derivative, window 21. Validate and test are not used for these choices.
3. Drift monitor: PCA (5 components) on `calibrate_1` after the same preprocessing. Hotelling T2 and Q limits at 95% and 99%. See ADR 0002.
4. Transfer: 20 tablets from `calibrate_2` picked by Kennard-Stone, paired with the same tablets on instrument 1. Piecewise direct standardisation (PDS) maps instrument-2 spectra to instrument-1 space. PDS window and components were picked on `validate_2` (half-window 8, 2 components). That is the edge of the search grid, so a wider search might do slightly better. Also tried: slope/bias correction of predictions on the same 20 tablets.

## Results (assay, units as in the source, mg per tablet)
Run locally and again on Databricks. The test_1 and test_2 raw numbers match to the third decimal.

| Set | RMSEP | R2 | Bias | SEP | Drift flag rate (T2 or Q, 99%) |
| --- | --- | --- | --- | --- | --- |
| test_1 (instrument 1, in distribution) | 4.29 | 0.926 | -0.15 | 4.29 | 5.4% |
| test_2 raw (instrument 2, no transfer) | 5.92 | 0.858 | -0.78 | 5.88 | 100% |
| test_2 after PDS | 4.61 | 0.914 | -0.17 | 4.62 | 2.6% |
| test_2 after slope/bias | 6.19 | 0.845 | 1.91 | 5.90 | 100% (spectra unchanged) |

Other numbers:
- CV RMSE on calibrate_1: 4.42. validate_1 RMSEP: 3.48.
- Drift flags at 95% on test_2 raw: T2 32%, Q 100%. At 99%: T2 16%, Q 100%.
- Calibration set flagged at 99%: 7.1% (limits are approximate on 155 samples). test_1 at 99%: 5.4%.
- Hardness (second target, same pipeline, 2 components): test_1 RMSEP 0.95, R2 0.33. Hardness is weakly predictable from these spectra with a linear model. Instrument 2 raw: 0.92, so no visible degradation; PDS 0.94. I do not claim a hardness soft sensor.

What this says:
- The instrument change raises error by about 38% (4.29 to 5.92) and shifts bias.
- T2/Q flags every instrument-2 spectrum. Q is the sensitive one.
- PDS recovers most of the loss (5.92 to 4.61, about 7% above instrument 1) and brings flag rates back to the in-distribution level.
- Slope/bias did not help here. 20 tablets give a noisy slope, and the change is in spectral shape, not a simple prediction offset.
- The drift flag is far more dramatic than the error change. A flag means "look", not "wrong".

## Architecture
```
.mat file -> UC volume workspace.brc.raw
   job b1-build-tables : bronze_spectra -> silver_spectra (QC) -> gold_reference
   job b1-train-register: PLS + drift monitor -> MLflow experiment -> UC model
                          workspace.brc.tablet_assay_pls, alias champion
   job b1-batch-score  : champion + drift_monitor.json -> gold_predictions
   serving endpoint brc-tablet-assay (same model, scale to zero)
```
Code is a Python package (`src/brc`) built into a wheel, stored in the volume and installed by the serverless job environment. Jobs are defined in a Databricks Asset Bundle (`databricks.yml`). Notebooks are in `databricks/`.

Why a wheel and notebooks: on this Free Edition workspace, serverless `spark_python_task` could not read the bundle's workspace files (`OSError: Input/output error`, S3 403 about server-side encryption keys). Notebook tasks plus a wheel in a UC volume work.

## What ran where
| Step | Where |
| --- | --- |
| Experiment with MLflow (SQLite store in `mlruns/`, gitignored), PDS, slope/bias, hardness | Local |
| pytest (12 tests, quality gate), ruff | Local |
| Delta tables bronze, silver, gold_reference (1310, 1310, 655 rows) | Databricks, serverless job |
| Training, MLflow experiment, UC registration, alias `champion` | Databricks, serverless job |
| Batch scoring to `workspace.brc.gold_predictions` (920 rows: test split, both instruments) | Databricks, serverless job |
| Serving endpoint `brc-tablet-assay` | Databricks, created, became READY, queried once with 5 spectra |

Databricks check: `gold_predictions` gives RMSEP 4.292 (instrument 1) and 5.923 (instrument 2), drift flag rate 5.4% and 100%. Same as local. Batch scoring on Databricks scores instrument 2 without transfer, on purpose. PDS and slope/bias were run locally only.

## Quality gates
- `tests/test_model_gate.py` fails if assay RMSEP on test_1 exceeds 5.0 (baseline 4.29 plus about 15%) or R2 falls below 0.90, or if PDS does not bring test_2 under 5.5.
- `tests/test_drift.py` requires the monitor to flag instrument 2 (above 95%) and not instrument 1 (below 15%).
- CI: `.github/workflows/ci.yml` runs ruff and pytest. It has not run on GitHub (nothing pushed). Data tests skip there unless the data is fetched.

## Limits
- Small data: 155 calibration tablets, one product, one lab. No claim beyond this dataset.
- PDS needs the same tablets measured on both instruments. Without that, a different method is needed.
- PDS window was tuned on `validate_2` and sits at the edge of the grid.
- One CV seed. No confidence intervals on RMSEP.
- The registered model needs the `brc` package at load time; it is shipped with the model through `code_paths`.
- Free Edition: serverless only, no commercial use. The serving endpoint is small and scales to zero.
- Batch scoring reads the drift monitor from a JSON file in the volume, not from the model registry. A production version would version it with the model.
- No retraining trigger, no alerting, no reference-lab feedback loop.
