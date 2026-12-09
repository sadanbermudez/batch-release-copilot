# Model card: tablet assay soft sensor (B1)

| | |
| --- | --- |
| Model | `tablet_assay_pls` (UC: `workspace.brc.tablet_assay_pls`, alias `champion`); Snowflake: `BRC.ML.TABLET_ASSAY_PLS` V2 |
| Type | Static regression: SNV, Savitzky-Golay first derivative (window 21), PLS with 5 components. Separate drift monitor: PCA (5 components), Hotelling T2 and Q residual limits at 95% and 99% |
| Version of this card | 1, 2026-12-09 |
| Owner | ML engineer (model), PAT lead (use) |
| Decisions | ADR 0001 (PLS before deep learning), ADR 0002 (T2 and Q drift), ADR 0006 (Snowflake path) |

## Intended use
- Predict the assay of a tablet from its NIR spectrum (600 to 1898 nm, 650 points) on the instrument it was calibrated on.
- Flag spectra that do not look like the calibration set, so a person checks the instrument or the material.
- Prototype context: show the full loop of train, register, score, detect drift, repair by calibration transfer.
- In a client deployment (wave 1 SOW): monitoring and in-process use, with a process scientist reading the value and the flag.

## Out of scope
- Batch release decisions. Not in wave 1, and not without a separate validation as a critical application (Annex 22 scope).
- Any product, formulation, assay range or instrument other than the calibration data. The 2002 shootout covers one product and one lab.
- Use on instrument 2 without calibration transfer. Error rises by about 38% and every spectrum is flagged.
- Hardness prediction. Hardness RMSEP is 0.95 with R2 0.33 on instrument 1. No hardness soft sensor is claimed.
- Use of a prediction when the drift flag is raised, without a person reviewing it.

## Data
- IDRC 2002 pharmaceutical tablet shootout, 655 tablets measured on two spectrometers. Source: <https://eigenvector.com/resources/data-sets/nir-spectra-of-pharmaceutical-tablets-from-shootout/>. No licence stated, so the data is not in the repo.
- Splits as delivered: calibrate 155, validate 40, test 460.
- Assay range (mg per tablet): calibrate 152 to 239, validate 188 to 200, test 154 to 238.
- All model choices (preprocessing, components) by 5-fold CV on `calibrate_1` only. Validate and test were not used for those choices. The PDS window was tuned on `validate_2`.

## Metrics (assay, test set, 99% limits)
| Set | RMSEP | R2 | Bias | Drift flag rate |
| --- | --- | --- | --- | --- |
| test_1, instrument 1 | 4.29 | 0.926 | -0.15 | 5.4% |
| test_2, instrument 2, no transfer | 5.92 | 0.858 | -0.78 | 100% |
| test_2 after PDS (20 paired tablets) | 4.61 | 0.914 | -0.17 | 2.6% |
| test_2 after slope/bias correction | 6.19 | 0.845 | 1.91 | 100% |

- CV RMSE on calibrate_1: 4.42. validate_1 RMSEP: 3.48. R2 on validate is meaningless (narrow range).
- Reproduced to 3 decimals on Databricks (4.292, 5.923) and on Snowflake (4.292, 5.923); Snowflake predictions equal a local fit within 3e-12.
- Calibration data itself flags 7.1% at 99%.

## Release gates
- `tests/test_model_gate.py`: RMSEP on test_1 at most 5.0, R2 at least 0.90, PDS brings test_2 under 5.5.
- `tests/test_drift.py`: instrument 2 flagged above 95%, instrument 1 below 15%.

## Limits
- Small data: 155 calibration tablets, one product, one lab, one CV seed, no confidence intervals on RMSEP.
- Linear model. Accuracy is bounded by PLS until a gap is shown (ADR 0001).
- PDS needs the same tablets measured on both instruments. The chosen PDS window is at the edge of the search grid.
- Drift limits are approximate on 155 samples, so the in-distribution flag rate is not exactly nominal.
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
- Re-validation triggers: new instrument, new formulation, new assay range, change of preprocessing or method.
