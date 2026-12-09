# Postmortem: instrument-2 feed arrives with a shifted wavelength axis

> **STAGED EXERCISE.** This did not happen in production. There is no plant and no real instrument feed behind it. The fault was injected on purpose into the public Shootout test data to rehearse detection, triage and the postmortem format. Everything below was produced by `scripts/staged_incident.py` on 2026-12-09; the raw numbers are in `docs/results/incident_staged.json`. The timeline is in scoring batches, not clock time, because there was no clock. People and roles are the roles from [03-observability.md](../architecture/03-observability.md); no person is named or blamed.

| | |
| --- | --- |
| Severity (if it were real) | P1: wrong assay values on an active release stream |
| Component | B1 tablet soft sensor, instrument-2 scoring path (PDS transfer, PLS model, T2/Q monitor) |
| Detection | Hotelling T2 / Q drift monitor, 99 % limits |
| Time to detect | the first faulted batch (0 batches of lag) |
| Customer impact | none in the exercise; the counterfactual impact is stated below |

## Summary
During the replay, the instrument-2 feed started delivering spectra whose wavelength axis was shifted by +4 nm (two channels of the 2 nm grid). The soft sensor kept answering, and every answer was wrong by about 40 mg per tablet (about 20 % of a 200 mg tablet). The drift monitor flagged 100 % of tablets from the first faulted batch, while the 15 batches before it stayed quiet. The model has no way to know the axis is wrong, so without the monitor the only sign would have been the reference assay, hours or days later.

## Timeline (replayed stream, 30 batches of 10 tablets from the 460-tablet test set of instrument 2)
| Step | What happened |
| --- | --- |
| Batches 1 to 15 | Normal feed. Flag rate per batch 0 to 10 %, per-batch RMSEP 2 to 5 mg. No alert (false alerts before the fault: 0). |
| Batch 16 | Fault begins. The axis is shifted +4 nm. 100 % of tablets exceed a 99 % limit (T2 or Q). Per-batch RMSEP 42.6 mg. The alert rule (a batch with at least 30 % of tablets flagged) fires. |
| Batches 17 to 30 | Fault continues. Every batch alerts (missed after the fault: 0 of 15). RMSEP stays 38 to 43 mg. |
| Triage (what the runbook asks) | PAT lead sees the alert, checks recent instrument or material changes, and finds none. |
| Mitigation (what the runbook asks) | Stop publishing soft-sensor values for instrument 2, fall back to the lab assay, fix the feed, replay the quarantined batches. |

## Detection
Statistics on the full 460 tablets, same model and monitor, with and without the fault:

| | flagged at 99 % (T2 or Q) | median T2 (limit 16.2) | median Q (limit 0.0093) | RMSEP (mg) | bias (mg) |
| --- | --- | --- | --- | --- | --- |
| Instrument 2 after PDS, clean | 2.6 % | 2.0 | 0.0030 | 4.6 | -0.2 |
| Same tablets, axis shifted +4 nm | 100 % | 13.6 | 0.0173 | 40.5 | -40.1 |
| Instrument 1 reference (training instrument) | 5.4 % | | | | |

Both statistics rise: median T2 about 7 times and median Q about 6 times the clean value. The median Q ends up at 1.9 times its 99 % limit, the median T2 stays just under its limit (13.6 against 16.2), so Q is the statistic that crosses first. I did not test whether this Q-first pattern separates an axis fault from a real composition or instrument change, so the runbook should not treat it as a diagnostic.

Sensitivity of the same monitor to smaller shifts (all 460 tablets):

| Axis shift | 0.5 nm | 1 nm | 2 nm | 4 nm | 8 nm |
| --- | --- | --- | --- | --- | --- |
| Tablets flagged at 99 % | 4 % | 6 % | 20 % | 100 % | 100 % |
| RMSEP (mg) | 6.9 | 11.1 | 20.5 | 40.5 | 76.3 |

## Impact
- In the exercise: none. No value left the process, and no release decision depended on it.
- Counterfactual, if the monitor had not existed: every instrument-2 answer from batch 16 on would have been about 40 mg low (about 20 % below the true value), which would look like a real potency problem. Nobody would have been alerted by the model itself.
- Limit of the monitor, found by this exercise: a 1 nm shift raises the error to 11 mg (more than twice the clean 4.6 mg) but flags only 6 % of tablets, which is the same as normal calibration noise at a 99 % limit. A 2 nm shift flags 20 %, still under the 30 % batch rule. The batch rule detects shifts of about 3 nm and up, not smaller ones.

## Root cause
Technical: the scoring path trusts the wavelength axis that arrives with the spectra. The model and the PDS transfer are calibrated to channels, so a shifted axis changes which absorbance is read at each channel, and the PLS model turns that into a systematic bias. Nothing in the pipeline compares the incoming axis to the calibrated one.
Contributing: the drift monitor is the only check on this path, and it measures spectra shape, not provenance. There is no schema contract on the axis (start, step, length) at the point where the feed enters `silver_spectra`.

(For the exercise the cause was injected, so "why did the feed break" has no real answer. In a real incident the causes to check would be a spectrometer firmware or calibration change, a vendor export setting, or a mislabelled file.)

## What went well
- The monitor caught the fault at the first faulted batch, with 0 false alerts in the 15 clean batches.
- The design principle held: a flag means "look". The flag fired together with a real error, but B1 already showed the reverse, flags at 100 % with a smaller error change, so the flag alone never proves wrongness.

## What did not go well (found by the exercise)
- Detection depends on the batch rule. Shifts under about 3 nm raise the error with no alert.
- There is no guard that would have stopped the bad values from being written to `gold_predictions` and shown. Detection is after the fact.
- There is no test that replays a corrupted axis through the monitor in CI.

## Actions
| # | Action | Owner (role) | Status |
| --- | --- | --- | --- |
| 1 | Add an axis contract check at ingestion: start wavelength, step and length must equal the calibrated axis within 0.1 nm, otherwise quarantine the batch | data engineer | proposed |
| 2 | Quarantine, not just alert: score batches with a 99 % flag rate above the alert rule into a held table that needs PAT-lead release | data engineer | proposed |
| 3 | Add a lower-threshold, trend-based rule (daily flag rate against the instrument baseline) for small shifts; evaluate it with `scripts/staged_incident.py --shift 1` and `--shift 2` | ML engineer | proposed |
| 4 | Keep this scenario as a regression test: replay with a 4 nm shift and assert the alert fires and the clean stream stays quiet (the synthetic version already runs in `tests/test_drift_synthetic.py`) | ML engineer | partly done |
| 5 | Test whether Q-first versus T2-first separates axis faults from real changes, and only then add it to the on-call runbook ([03-observability.md](../architecture/03-observability.md)) | ML engineer | proposed |

## How to reproduce
`bash scripts/get_data.sh`, then `python scripts/staged_incident.py` (about a minute; it retrains the B1 model locally with the same code the Databricks job uses, it does not call the serving endpoint). Parameters: `--shift` in nm. The stream uses a fixed seed. Limits of the exercise: one simulated fault type, one instrument, one seed, the shift applied to raw spectra before PDS, and the 30 % batch rule chosen by me for this exercise (the architecture doc's production rule is a daily Q flag rate above 50 %, which this fault also exceeds).
