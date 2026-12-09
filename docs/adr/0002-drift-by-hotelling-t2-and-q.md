# ADR 0002: Drift detection by Hotelling T2 and Q residual

Status: accepted, 2026-12-09

## Context
A deployed soft sensor must say when an incoming spectrum no longer looks like the calibration set. The shootout data has a second spectrometer, which stages a real instrument change.

## Decision
Fit PCA (5 components) on the preprocessed calibration spectra. For each new spectrum compute:
- Hotelling T2: distance inside the model plane. Limit from the F distribution.
- Q residual (squared prediction error): distance from the plane. Limit by the Jackson-Mudholkar approximation.

Limits at 95% and 99%. A spectrum is flagged if either statistic exceeds its limit. The monitor is saved as JSON next to the model and read by batch scoring.

## Why
- It is the standard PAT and chemometrics monitor. It needs no labels, so it works when reference assays arrive late or never.
- It is cheap to compute and easy to explain to a QA reader.
- Q catches new variation the model has never seen, such as an instrument change. T2 catches extreme but familiar variation.

## Consequences
- Flag rates on in-distribution data are not exactly nominal (calibration data flags at about 7% at 99%, because limits are approximations on a small sample). Alert on the rate moving, not on single flags.
- A flag says the input is unusual, not that the prediction is wrong. Raw instrument 2 is flagged on all spectra yet its error is only about 38% higher.
- Fixed PCA means a slow process change also flags. Retraining policy is out of scope for B1.
