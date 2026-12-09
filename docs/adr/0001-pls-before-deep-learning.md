# ADR 0001: PLS regression before deep learning

Status: accepted, 2026-12-09

## Context
B1 predicts tablet assay from 650-point NIR spectra. The training set is 155 tablets. Spectra are smooth and strongly collinear.

## Decision
Use preprocessing (SNV, Savitzky-Golay derivative) plus partial least squares (PLS) regression. Choose the number of components and the filter by 5-fold CV on the calibration set only.

## Why
- 155 samples against 650 variables. A neural network would have far more parameters than samples and would need heavy regularisation to match PLS.
- PLS is the accepted method in PAT and in regulatory filings for NIR. Reviewers know it. Loadings and regression vectors can be inspected.
- It trains in seconds, so the CV grid is cheap and the result is reproducible.
- It gives a clean baseline. A deep model has to beat it on `test_1` with a stated margin to be worth the cost.

## Consequences
- Accuracy is bounded by a linear model. We accept that until a baseline gap is shown.
- Calibration transfer and drift monitoring matter more than the regressor here, so effort goes there.
- A later ADR may revisit a 1D CNN if a larger dataset appears. Not done in B1.
