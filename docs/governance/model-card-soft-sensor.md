# Model card: tablet assay soft sensor (B1)

| | |
| --- | --- |
| Model | `tablet_assay_pls` (UC: `workspace.brc.tablet_assay_pls`, alias `champion`); Snowflake: `BRC.ML.TABLET_ASSAY_PLS` V2 |
| Type | Static regression: SNV, Savitzky-Golay first derivative (window 21), PLS with 5 components. Separate drift monitor: PCA (5 components), Hotelling T2 and Q residual limits at 95% and 99% |
| Version of this card | 2, 2026-12-09 |
| Owner | Development role: the author. A GxP use needs a system owner in QA, a process owner (PAT lead) and an IT service owner |
| Decisions | ADR 0001 (PLS before deep learning), ADR 0002 (T2 and Q drift), ADR 0006 (Snowflake path) |

## Intended use
- Predict the assay of a tablet from its NIR spectrum (600 to 1898 nm, 650 points) on the instrument it was calibrated on.
- Flag spectra that do not look like the calibration set, so a person checks the instrument or the material.
- Prototype context: show the full loop of train, register, score, detect drift, repair by calibration transfer.
- In a client deployment (wave 1 SOW): monitoring, and in-process decisions only where an SOP defines the action, with a process scientist reading the value and the flag. Use in place of release testing (RTRT) needs approval of the control strategy by the authority and is out of scope.

## Out of scope
- Batch release decisions. Not in wave 1, and not without a separate validation as a critical application (Annex 22 scope).
- Any product, formulation, assay range or instrument other than the calibration data. The 2002 shootout covers one product and one lab.
- Use on instrument 2 without calibration transfer. Error rises by about 38% and every spectrum is flagged.
- Hardness prediction. Hardness RMSEP is 0.95 with R2 0.33 on instrument 1. No hardness soft sensor is claimed.
- Use of a prediction when the drift flag is raised, without a person reviewing it.

## Data
- IDRC 2002 pharmaceutical tablet shootout, 655 tablets measured on two spectrometers. Off-line transmission measurements on benchtop instruments, not in-line press-feed-frame spectra. No claim for in-line use. Source: <https://eigenvector.com/resources/data-sets/nir-spectra-of-pharmaceutical-tablets-from-shootout/>. No licence stated, so the data is not in the repo.
- Splits as delivered: calibrate 155, validate 40, test 460.
- Assay range (mg per tablet): calibrate 152 to 239, validate 188 to 200, test 154 to 238.
- All model choices (preprocessing, components) by 5-fold CV on `calibrate_1` only. Validate and test were not used for those choices. The PDS window was tuned on `validate_2` only, on a widened grid (`docs/b1-soft-sensor.md`).

## Metrics (assay, test set, 99% limits; 95% bootstrap intervals)
| Set | RMSEP | R2 | Bias | Drift flag rate |
| --- | --- | --- | --- | --- |
| test_1, instrument 1 | <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n--> (<!--n:b1:assay.bootstrap_95.test_1.rmsep.0:.2f-->3.13<!--/n--> to <!--n:b1:assay.bootstrap_95.test_1.rmsep.1:.2f-->5.65<!--/n-->) | <!--n:b1:assay.metrics.test_1.r2:.3f-->0.926<!--/n--> | <!--n:b1:assay.metrics.test_1.bias:.2f-->-0.15<!--/n--> | <!--n:b1:assay.drift.test_1.any_99:pct1-->5.4%<!--/n--> |
| test_2, instrument 2, no transfer | <!--n:b1:assay.metrics.test_2_raw.rmsep:.2f-->5.92<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_raw.rmsep.0:.2f-->4.99<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_raw.rmsep.1:.2f-->7.03<!--/n-->) | <!--n:b1:assay.metrics.test_2_raw.r2:.3f-->0.858<!--/n--> | <!--n:b1:assay.metrics.test_2_raw.bias:.2f-->-0.78<!--/n--> | <!--n:b1:assay.drift.test_2_raw.any_99:pct0-->100%<!--/n--> |
| test_2 after PDS (20 paired tablets) | <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.0:.2f-->3.81<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.1:.2f-->5.96<!--/n-->) | <!--n:b1:assay.metrics.test_2_pds.r2:.3f-->0.908<!--/n--> | <!--n:b1:assay.metrics.test_2_pds.bias:.2f-->0.29<!--/n--> | <!--n:b1:assay.drift.test_2_pds.any_99:pct1-->1.5%<!--/n--> |
| test_2 after slope/bias correction | <!--n:b1:assay.metrics.test_2_slope_bias.rmsep:.2f-->6.19<!--/n--> (<!--n:b1:assay.bootstrap_95.test_2_slope_bias.rmsep.0:.2f-->5.35<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_slope_bias.rmsep.1:.2f-->7.21<!--/n-->) | <!--n:b1:assay.metrics.test_2_slope_bias.r2:.3f-->0.845<!--/n--> | <!--n:b1:assay.metrics.test_2_slope_bias.bias:.2f-->1.91<!--/n--> | 100% |

- Validation set (188 to 200 mg, SD <!--n:b1:assay.validate_1_sd:.1f-->2.4<!--/n-->): RMSEP <!--n:b1:assay.metrics.validate_1.rmsep:.2f-->3.48<!--/n-->. There is no demonstrated skill over the mean in the narrow, production-like range. The headline figures above are dominated by a wide-range test set (SD <!--n:b1:assay.test_1_sd:.1f-->15.8<!--/n-->). R2 on the validation set is negative and meaningless.
- CV RMSE on calibrate_1: <!--n:b1:assay.cv_rmse:.2f-->4.42<!--/n-->.
- Reproduced to 3 decimals on Databricks (4.292, 5.923) and on Snowflake (4.292, 5.923); Snowflake predictions equal a local fit within 3e-12.
- Drift alarm false-positive rate on in-control instrument-1 data (validate_1 plus test_1, 99% limits): <!--n:b1:assay.false_alarm_in_control.rate:pct1-->5.2%<!--/n-->, against 1% nominal. The calibration data itself flags <!--n:b1:assay.false_alarm_in_control.calibrate_1_in_sample_rate:pct1-->7.1%<!--/n-->. With 5 spectra per batch, P(at least one false flag) is <!--n:b1:assay.false_alarm_in_control.p_any_flag_in_5_spectra:pct0-->23%<!--/n-->. Details in `docs/b1-soft-sensor.md`.

## Release gates
- `tests/test_model_gate.py`: RMSEP on test_1 at most 5.0, R2 at least 0.90, PDS brings test_2 under 5.5.
- `tests/test_drift.py`: instrument 2 flagged above 95%, instrument 1 below 15%.

## Limits
- Small data: 155 calibration tablets, one product, one lab, one CV seed. Bootstrap intervals are in `docs/b1-soft-sensor.md`; R2 depends on range and is reported, not gated.
- Linear model. Accuracy is bounded by PLS until a gap is shown (ADR 0001).
- PDS needs the same tablets measured on both instruments. The PDS setting is picked on a 40-tablet set and is not sharply determined.
- Drift limits are approximate on 155 samples. The observed in-control false-alarm rate is about five times nominal, so the alarm is a prompt to look, not a control.
- A flag says the input is unusual, not that the prediction is wrong.
- On Databricks the drift monitor is a JSON file in a volume, not versioned with the model. On Snowflake it is inside the model version.
- PDS and slope/bias ran locally only. Batch scoring on Databricks scores instrument 2 without transfer on purpose.
- Online endpoint latency not measured.

## Monitoring
- Daily drift flag rate per instrument, with warning and critical rules ([../architecture/03-observability.md](../architecture/03-observability.md)).
- Rolling RMSEP against late reference assays: design, not built.
- Model version in every prediction row.

## Human oversight
- A process scientist reads the prediction and the flag. A critical drift alert goes to the PAT lead, who checks for an instrument or material change and starts the transfer procedure under change control.
- Promotion of a new version needs the gates above plus a human release approval ([../architecture/02-environments-and-promotion.md](../architecture/02-environments-and-promotion.md)).
- A retrained model is a changed model: change control, re-validation against the triggers below and independent test data.
- Re-validation triggers: new instrument, new formulation, new assay range, change of preprocessing or method.
