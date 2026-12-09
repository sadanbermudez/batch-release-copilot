# B1: Tablet quality soft sensor

## What
A model that predicts tablet **assay** (and hardness) from a near-infrared spectrum, plus a monitor that says when a spectrum no longer looks like the calibration data. The second spectrometer in the dataset stands in for a real instrument change.

## Why
In pharma manufacturing a soft sensor is only useful if it is monitored. A model that is right on the day of calibration and silently wrong after an instrument swap is a quality risk. B1 shows the full loop: train, register, score in batch, detect drift, repair with calibration transfer.

## Data and what it is not
IDRC 2002 pharmaceutical tablet shootout, 655 tablets, each measured on two spectrometers, 650 points from 600 to 1898 nm. Source: <https://eigenvector.com/resources/data-sets/nir-spectra-of-pharmaceutical-tablets-from-shootout/>. The source states no licence, so the data is not in this repo. `scripts/get_data.sh` downloads it.

These are **off-line transmission measurements of single tablets on two benchtop instruments**. They are not in-line press-feed-frame spectra. The synthetic batch records and SOP-NIR-003 in this repo describe in-line probes with a window that fouls; that presentation, motion and fouling physics are not in the data. So this is a calibration and calibration-transfer study, **not an in-line PAT validation**, and it makes no claim for in-line use. The model is **not suitable for real-time release testing (RTRT) as it stands**: RTRT would need a control strategy approved in the marketing authorisation, a client calibration and ongoing comparison with the reference method (see `docs/consulting/07-validation-approach.md`).

The model predicts single-tablet assay in mg per tablet. Batch records compare an in-line mean in % label claim with batch HPLC; that is a different quantity and a different reference method.

Splits as delivered: calibrate 155, validate 40, test 460 tablets.
Assay range: calibrate 152-239 (SD 22.0), validate 188-200 (SD <!--n:b1:assay.validate_1_sd:.1f-->2.4<!--/n-->), test 154-238 (SD <!--n:b1:assay.test_1_sd:.1f-->15.8<!--/n-->). The validate set is narrow, like a production batch, so R2 on it is negative and meaningless. Use RMSEP there. Note what that RMSEP says: on the narrow, production-like range the model error (<!--n:b1:assay.metrics.validate_1.rmsep:.2f-->3.48<!--/n--> mg) is larger than the spread of the set itself (SD <!--n:b1:assay.validate_1_sd:.1f-->2.4<!--/n--> mg), so inside that range it shows no demonstrated skill over predicting the mean. The headline R2 comes from a test set whose range (about 77 to 119% of a 200 mg tablet) is far wider than any commercial batch.

## Method
1. SNV, then Savitzky-Golay derivative (window and derivative order chosen by CV), then PLS.
2. Components and filter chosen by 5-fold CV on `calibrate_1` only. Chosen for assay: 5 components, first derivative, window 21. Validate and test are not used for these choices. `cv_rmse` is the minimum over a 60-configuration grid, so it is slightly optimistic.
3. Drift monitor: PCA (5 components) on `calibrate_1` after the same preprocessing. Hotelling T2 and Q limits at 95% and 99%. See ADR 0002.
4. Transfer: 20 tablets from `calibrate_2` picked by Kennard-Stone, paired with the same tablets on instrument 1. Piecewise direct standardisation (PDS) maps instrument-2 spectra to instrument-1 space. Also tried: slope/bias correction of predictions on the same 20 tablets.
5. PDS settings are picked on `validate_2` only, never on `test_2`. The first grid (half-window 3, 5, 8; 2, 3, 5 components) put the best window at its edge, so the grid was widened to half-windows 3, 5, 8, 12, 16, 24 and 1, 2, 3, 5, 8 components (30 settings) and the selection repeated on `validate_2` only. Result: half-window <!--n:b1:assay.metrics.pds_params.half_window:d-->8<!--/n-->, <!--n:b1:assay.metrics.pds_params.n_components:d-->1<!--/n--> component. The window is now interior; 1 component is the smallest possible value. The earlier setting (8, 2 components) gave test_2 RMSEP 4.61; the new one gives <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n-->. Both lie well inside the confidence interval below. `validate_2` has 40 tablets with an SD of 2.4, so it cannot separate neighbouring settings. I kept the setting the protocol selects and did not retune on the test set.
6. Uncertainty: percentile bootstrap over tablets (2,000 resamples, seed 0) for RMSEP and R2, and a paired bootstrap for differences on the same tablets.

## Results (assay, mg per tablet)
Run locally and again on Databricks. The test_1 and test_2 raw numbers match to the third decimal. The intervals are 95% bootstrap intervals over the 460 test tablets.

| Set | RMSEP (95% CI) | R2 (95% CI) | Bias | Drift flag rate (T2 or Q, 99%) |
| --- | --- | --- | --- | --- |
| test_1 (instrument 1, in distribution) | <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n--> (<!--n:b1:assay.bootstrap_95.test_1.rmsep.0:.2f-->3.13<!--/n--> to <!--n:b1:assay.bootstrap_95.test_1.rmsep.1:.2f-->5.65<!--/n-->) | <!--n:b1:assay.metrics.test_1.r2:.3f-->0.926<!--/n--> (<!--n:b1:assay.bootstrap_95.test_1.r2.0:.2f-->0.87<!--/n--> to <!--n:b1:assay.bootstrap_95.test_1.r2.1:.2f-->0.96<!--/n-->) | <!--n:b1:assay.metrics.test_1.bias:.2f-->-0.15<!--/n--> | <!--n:b1:assay.drift.test_1.any_99:pct1-->5.4%<!--/n--> |
| test_2 raw (instrument 2, no transfer) | <!--n:b1:assay.metrics.test_2_raw.rmsep:.2f-->5.92<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_raw.rmsep.0:.2f-->4.99<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_raw.rmsep.1:.2f-->7.03<!--/n-->) | <!--n:b1:assay.metrics.test_2_raw.r2:.3f-->0.858<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_raw.r2.0:.2f-->0.80<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_raw.r2.1:.2f-->0.90<!--/n-->) | <!--n:b1:assay.metrics.test_2_raw.bias:.2f-->-0.78<!--/n--> | <!--n:b1:assay.drift.test_2_raw.any_99:pct0-->100%<!--/n--> |
| test_2 after PDS | <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.0:.2f-->3.81<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.1:.2f-->5.96<!--/n-->) | <!--n:b1:assay.metrics.test_2_pds.r2:.3f-->0.908<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_pds.r2.0:.2f-->0.86<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_pds.r2.1:.2f-->0.94<!--/n-->) | <!--n:b1:assay.metrics.test_2_pds.bias:.2f-->0.29<!--/n--> | <!--n:b1:assay.drift.test_2_pds.any_99:pct1-->1.5%<!--/n--> |
| test_2 after slope/bias | <!--n:b1:assay.metrics.test_2_slope_bias.rmsep:.2f-->6.19<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_slope_bias.rmsep.0:.2f-->5.35<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_slope_bias.rmsep.1:.2f-->7.21<!--/n-->) | <!--n:b1:assay.metrics.test_2_slope_bias.r2:.3f-->0.845<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_slope_bias.r2.0:.2f-->0.79<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_slope_bias.r2.1:.2f-->0.89<!--/n-->) | <!--n:b1:assay.metrics.test_2_slope_bias.bias:.2f-->1.91<!--/n--> | 100% (spectra unchanged) |

Paired bootstrap on the same 460 tablets (95% CI of the RMSEP difference): raw minus PDS on instrument 2 = <!--n:b1:assay.bootstrap_95.paired_diff_rmsep_raw_minus_pds_test_2.0:.2f-->0.77<!--/n--> to <!--n:b1:assay.bootstrap_95.paired_diff_rmsep_raw_minus_pds_test_2.1:.2f-->1.59<!--/n--> mg, so PDS improves on raw instrument 2 and the interval excludes zero. PDS minus instrument 1 = <!--n:b1:assay.bootstrap_95.paired_diff_rmsep_pds_minus_test_1.0:.2f-->0.24<!--/n--> to <!--n:b1:assay.bootstrap_95.paired_diff_rmsep_pds_minus_test_1.1:.2f-->0.80<!--/n--> mg, so PDS does not fully close the gap to instrument 1.

Other numbers:
- CV RMSE on calibrate_1: <!--n:b1:assay.cv_rmse:.2f-->4.42<!--/n-->. validate_1 RMSEP: <!--n:b1:assay.metrics.validate_1.rmsep:.2f-->3.48<!--/n--> (95% CI <!--n:b1:assay.bootstrap_95.validate_1.rmsep.0:.2f-->2.93<!--/n--> to <!--n:b1:assay.bootstrap_95.validate_1.rmsep.1:.2f-->4.00<!--/n-->), against a validate_1 SD of <!--n:b1:assay.validate_1_sd:.1f-->2.4<!--/n-->.
- Against a +/-10 mg specification half-width (95.0 to 105.0% of 200 mg), the test_1 RMSEP is about 43% of the half-width. That is a rough fit-for-purpose reading, not a validated one, because the specification and the reference-method uncertainty are the client's to set.
- Drift flags at 95% on test_2 raw: T2 32%, Q 100%. At 99%: T2 16%, Q 100%.
- Hardness (second target, same pipeline): test_1 RMSEP 0.95, R2 0.33. Hardness is weakly predictable from these spectra with a linear model. I do not claim a hardness soft sensor.

### Drift alarm false-positive rate on in-control data
In-control data here means instrument-1 spectra that were not used to build the monitor: `validate_1` plus `test_1`, <!--n:b1:assay.false_alarm_in_control.n_spectra:d-->500<!--/n--> spectra. At the nominal 99% limits (T2 or Q) the observed false-alarm rate is <!--n:b1:assay.false_alarm_in_control.rate:pct1-->5.2%<!--/n--> (95% Wilson interval <!--n:b1:assay.false_alarm_in_control.wilson_95.0:pct1-->3.6%<!--/n--> to <!--n:b1:assay.false_alarm_in_control.wilson_95.1:pct1-->7.5%<!--/n-->), about five times the nominal 1% for one limit and still above the roughly 2% expected for two limits combined. On the calibration spectra themselves it is <!--n:b1:assay.false_alarm_in_control.calibrate_1_in_sample_rate:pct1-->7.1%<!--/n-->. The limits are approximate with 155 calibration samples, and the Q limit is the one that is too tight.

Consequence for a batch rule: with 5 spectra per batch, the chance of at least one false flag is <!--n:b1:assay.false_alarm_in_control.p_any_flag_in_5_spectra:pct0-->23%<!--/n-->. A rule such as "withhold the NIR result if more than 10% of spectra are flagged" can only trigger at 0% or at least 20% flagged with 5 spectra, so it is not operable at that sample size (see SOP-NIR-003 and the SOW acceptance criteria). A workable rule needs a lower per-spectrum false-alarm rate or at least about 20 spectra per batch. The alarm is a "look" signal, not a control, until the limits are calibrated empirically (for example by leave-one-out T2 and Q on the calibration set).

What this says:
- The instrument change raises error by about 38% (4.29 to 5.92) and shifts bias. The two intervals overlap; the paired difference does not.
- T2/Q flags every instrument-2 spectrum. Q is the sensitive one.
- PDS recovers most of the loss and brings flag rates back to the in-control level.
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
| pytest (quality gates, bootstrap and drift tests), ruff | Local |
| Delta tables bronze, silver, gold_reference (1310, 1310, 655 rows) | Databricks, serverless job |
| Training, MLflow experiment, UC registration, alias `champion` | Databricks, serverless job |
| Batch scoring to `workspace.brc.gold_predictions` (920 rows: test split, both instruments) | Databricks, serverless job |
| Serving endpoint `brc-tablet-assay` | Databricks, created, became READY, queried once with 5 spectra |

Databricks check (earlier run): `gold_predictions` gave RMSEP 4.292 (instrument 1) and 5.923 (instrument 2), drift flag rate 5.4% and 100%, the same as local. Batch scoring on Databricks scores instrument 2 without transfer, on purpose. PDS, slope/bias and the bootstrap intervals were run locally only.

## Quality gates
- `tests/test_model_gate.py` fails if assay RMSEP on test_1 exceeds 5.0 (baseline 4.29 plus about 15%) or R2 falls below 0.90, or if PDS does not bring test_2 under 5.5.
- `tests/test_drift.py` requires the monitor to flag instrument 2 (above 95%) and not instrument 1 (below 15%).
- CI: `.github/workflows/ci.yml` runs ruff and pytest. Data tests skip where the raw data is absent, so they run locally (`scripts/check.py`) and not on a runner that has not fetched the data. A skipped gate is not evidence.

## Limits
- Small data: 155 calibration tablets, one product, one lab. No claim beyond this dataset.
- Off-line transmission data on benchtop instruments. No in-line PAT claim, no RTRT claim.
- In the narrow, production-like range the model shows no skill over the mean (validate_1). The question a plant needs answered is whether a 2 to 3% drift in label claim is detectable; this data cannot answer it.
- PDS needs the same tablets measured on both instruments (20 here, one instrument pair). Without that, a different method is needed. The PDS setting was tuned on a 40-tablet set and is not sharply determined.
- One CV seed. Bootstrap intervals treat tablets as independent.
- The drift alarm over-fires on in-control data (see above) and is not a control as it stands.
- The registered model needs the `brc` package at load time; it is shipped with the model through `code_paths`.
- Free Edition: serverless only, no commercial use. The serving endpoint is small and scales to zero.
- Batch scoring reads the drift monitor from a JSON file in the volume, not from the model registry. A production version would version it with the model.
- No retraining trigger, no alerting, no reference-lab feedback loop. A retrained model is a changed model and would need change control and re-validation.
