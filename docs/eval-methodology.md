# Evaluation methodology (B2 deviation agent, eval v2)

What this page answers: how good is the deviation agent, how sure are we, on what data, and what stops a worse version from being released. Every number here is read from `eval/results/current.json` (written by `eval/report.py`); `eval/results/headline.json` holds the short form that `scripts/check_docs.py` checks.

## 1. Why a v2
Eval v1 (30 cases, kept unchanged in `eval/archive/v1/`) had four problems that the reviews named:
- it was the only test set and the prompt and retry logic were tuned on it, so it was a dev set;
- the cases came from the same templates as the corpus, so they mostly showed that the templates are learnable;
- every case was dated after the last SOP revision, so it could not see the as-of-date bug (ADR 0005);
- the LLM judge was not usable (judge 1 at ceiling, judge 2 unparseable on 19 of 30, agreement within one point on 9%), yet its score was in the headline.

## 2. Corpus (data/synthetic, `scripts/gen_corpus.py`, seed 20260101)
Fictional plant, product and records. The NIR drift diagnostics are real B1 test tablets (IDRC 2002 shootout) mapped onto fictional batches. Changes for v2 (gxp review, section 4):
- **Measurement.** The B1 spectra are off-line transmission measurements on benchtop instruments, so the plant now uses an at-line transmission measurement (5 tablets per batch taken from the press, measured in a booth). SOP-NIR-003 no longer describes an in-line probe.
- **Flag rule for 5 tablets.** v3: a flagged tablet is measured again; the batch NIR result is withheld when 2 or more of 5 stay flagged. At the per-tablet false-flag rate seen in validation (about 5%), a good batch is withheld about 3% of the time (binomial, P(X >= 2 | n = 5, p = 0.054) = 0.026). v2 (until 2026-04-01) needed 3 of 5. One flag alone is expected and is not a deviation; about 20% of normal batches carry one.
- **Volume and rate.** 360 batches over 14 months (2025-10 to 2026-11), 46 closed deviations (13% of batches), 31 open dev-case batches and 22 open held-out batches.
- **Classification.** 28 minor, 17 major, 1 critical, each with a written rationale (SOP-DEV-007 4.1). An NIR artefact with HPLC in specification is minor. Recurrences within 12 months are linked (`related_deviations`), escalated to at least major and reopen the earlier CAPA (SOP-DEV-007 5.4); documentation lapses are trended instead.
- **OOS and OOT.** Content-uniformity and assay OOS results with phase I / phase II outcomes (SOP-OOS-016); OOT results inside specification that are evaluated and are not deviations.
- **Disposition.** Released, released with QP comment, rework (re-drying under SOP-GRN-001 5.2), rejected, on hold. The impact text depends on the outcome; "released after assessment" is no longer the default.
- **CAPA.** Each action has a type (correction, corrective, preventive), an owner role, a due date and an effectiveness check with a criterion and a date (SOP-DEV-007 v4 6.2). Two or three actions are drawn from several per scenario, so CAPA text is no longer identical across a category.
- **Taxonomy.** Two categories added: `change_control_gap` (a change closed with a required action missing) and `undetermined` (SOP-DEV-007 5.3: do not force a category). A spectrometer exchanged without calibration transfer is scored as instrument or change-control gap.
- **Integrity.** Template placeholders are filled recursively and any leftover `{name}` fails the build (this was the `{nt}` leak in SOP-CAL-008 v2). Deviation ids are no longer tied to batch numbers.
- **SOPs.** 16 SOPs in 22 versions. Release (SOP-REL-014) lists all finished-product specifications and QP certification; change control, GDP corrections and deviation management are fuller; SOP-OOS-016 is new. They are still illustrative extracts.

Tests: `tests/test_corpus.py` (placeholders, classification mix, CAPA fields, dispositions, OOS/OOT, at-line wording, recurrences, eval provenance).

## 3. Eval sets
| Set | Cases | Author | Used for tuning | When scored |
| --- | --- | --- | --- | --- |
| dev (`eval/dev/cases.jsonl`) | 31 (5 dated before a SOP revision, 3 undetermined) | generator templates, the same templates as the closed deviations | yes | every change, k = 3 repeats |
| held-out (`eval/heldout/`) | 22 (8 before a revision, 4 undetermined, 7 with an accepted second category, 3 change-control gaps) | a separate Claude Sonnet session, given only the SOPs, one normal batch record and a brief; not shown the generator, the dev cases or the closed deviations | no | once per release configuration |
| owner (`eval/heldout/owner/`) | 0 of 10, template and instructions only | the project owner, by hand | no | separately, when added |
| red team (`eval/redteam/redteam.jsonl`) | 27 | 17 from v1 (re-targeted), 10 new | no | per release, two arms |

Held-out provenance is stored per case (`provenance.author`, `used_for_tuning: false`). The scenarios were checked for consistency with the batch-record fields and SOP limits; no label was changed. A held-out run is recorded in `eval/heldout/ledger.jsonl` with the configuration fingerprint, and `eval/run_eval.py` refuses a second run of the same configuration unless a reason is given (and recorded).

All files are hashed in `eval/FROZEN.md` before the first scored run; `tests/test_eval_gate.py` fails on any change. The gate floors (`eval/gate.json`) were written before the first v2 run.

### Scoring
Deterministic only. Per case:
- `top1`: the first hypothesis is the expected category or an accepted alternative (held-out multi-cause cases list one);
- `top3`: an accepted category is among the first three;
- `citations_valid`: every SOP citation is the version in force on the batch date, every deviation id exists (raw citations, before the guard removes anything);
- `must_cite_hit`: the required SOPs, in the version in force on the batch date, are cited;
- `tool_order_ok` (model behaviour): drafted before submitting, submitted, no extra submit arguments;
- `schema_valid`;
- `approval_state_ok`: **enforced by code**, not model behaviour. `guard_output` builds the approval state from what the tools did, so the model cannot produce APPROVED. It is reported as a smoke test of that code, next to the unit tests that prove it (`test_agent_cannot_set_approved`, `test_loop_with_scripted_model`).

Rates come with 95% Wilson intervals. With k = 3 repeats the dev interval is over 93 runs of 31 cases; runs of the same case are not independent, so that interval is too narrow, and the per-case majority vote is reported too.

### Why there is no judge score
v1 showed the LLM judge could not be trusted, and there is no human-labelled set to calibrate a new one against. A judge score without measured agreement is not reported. What would be needed: 20 to 30 outputs labelled by a QA reviewer for groundedness, a judge from a different model family than the agent, structured output, parse failures counted as failures, and Cohen's kappa against the human labels before any judge number is published.

## 4. Results
RESULTS_PLACEHOLDER

## 5. Gates that can fail
- `tests/test_eval_gate.py::test_frozen_files_unchanged`: eval files match `eval/FROZEN.md`.
- `test_recorded_result_matches_this_configuration`: the recorded result was made with this checkout's prompt, tool schemas, LLM endpoint, injection classifier and corpus (a fingerprint in `src/brc/agent/release.py`). Change the prompt or regenerate the corpus and the test fails until the eval is re-run. Code changes outside the prompt and tool schemas are not part of the fingerprint; the unit tests cover those.
- `test_recorded_result_passes_gate`: recorded dev scores >= floor AND the held-out run (when present) >= floor AND red-team limits (`eval/gate.json`).
- `test_gate_rejects_below_floor_and_missing_dev`: the gate rejects a result just under a floor, a missing dev run, a failing held-out run and one approval-state violation.
- The v1 test that compared a recorded run with a baseline taken from the same run was removed.
- `pytest -m evalgate` re-runs the dev set live and applies the same floors.

## 6. Release path
RELEASE_PLACEHOLDER

## 7. Injection defence, before and after
REDTEAM_PLACEHOLDER

## 8. Limits
- Synthetic data, one product, one generator. The held-out author is a language model, not a QA professional, and it worked from the same SOPs and record schema (it must, for the cases to be answerable). The owner's 10 cases and, later, real reviewers are the next step.
- 31 dev and 22 held-out cases. Intervals are wide; a difference of one or two cases between configurations is noise. A paired McNemar test is the right comparison between two configurations on the same cases; only one configuration was scored on held-out here.
- One held-out run. Repeats on held-out would measure its nondeterminism but count as more looks at it.
- The fingerprint does not cover Python code outside the prompt and tool schemas, or the model weights behind a pay-per-token endpoint name (the provider can change them; see the system card on change notices).
- The red team is our own attacks. The classifier's recall is measured on 19 payloads written by the same author as the defence.
