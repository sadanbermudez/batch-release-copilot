# Audits and what was done about them

Four reviews of this repository, each by a reader with a different job, were run on 2026-12-09 against snapshot `c73a1b2`. The reports in this folder are verbatim (a dated header was added; local paths, personal identifiers and one company name were redacted). Fixes were made in separate passes by area.

| Audit | Report | Fixes recorded in |
| --- | --- | --- |
| GxP and CSV | [gxp-review.md](gxp-review.md) | This pass (governance, consulting and B1 documents); corpus and SOP fixes in [../eval-methodology.md](../eval-methodology.md) and the corpus generator |
| Principal engineer | [principal-review.md](principal-review.md) | [../security/fixes.md](../security/fixes.md) (approval path), [../eval-methodology.md](../eval-methodology.md) (evaluation), this pass (B1 and documentation mismatches) |
| Hiring manager | [hiring-manager.md](hiring-manager.md) | This pass (README, interview material moved out of the repository) |
| Security | [security.md](security.md) | [../security/fixes.md](../security/fixes.md); documentation staleness in this pass |

## Changes in the documentation and B1 pass

Privacy
- Personal e-mail, local user paths, the workspace host and the SQL warehouse id were removed from the working tree files that this pass owns. Settings now come from environment variables or job parameters. Git history still holds the old values until it is cleaned (see [../operations/security-scan.md](../operations/security-scan.md)).
- The interview preparation folder was moved out of the repository.

B1 (principal review M-8, GxP review S1-3)
- 95% bootstrap intervals for RMSEP and R2 on test_1, test_2 raw and test_2 after PDS, and paired bootstrap for the differences.
- The PDS grid was widened (it had selected a value at its edge) and re-tuned on `validate_2` only. The new setting is slightly worse on the test set (4.78 against 4.61); this is reported, and the test set was not used to choose.
- The drift alarm false-positive rate on in-control data is stated (5.2% against 1% nominal) with the consequence for a 5-spectra batch rule.
- The data is described as off-line transmission measurements, not in-line PAT data, and as not suitable for real-time release testing as it stands. The validation-set RMSEP against its SD is stated next to the headline figures.

Documentation consistency (principal review section 3, hiring-manager section 4)
- README rewritten around one story, five numbers, the audits and the limits.
- The architecture, NFR, cost, system card and threat model no longer carry the old gpt-oss-120b numbers; B2 figures are tied to the results files.
- `scripts/check_docs.py` (run by `scripts/check.py`) compares numbers in the docs with `docs/results/b1_local_results.json` and the B2 results file, warns if the B2 file is missing, and fails on known stale phrases.
- B3, B5 and B6 are no longer described as not started or in progress; ADR 0003 is no longer described as missing; table names in the governance documents match ADR 0009; the B3 fit count and "branch" references were corrected.

Governance and consulting (GxP review section 3)
- Fixes 1 to 26 and 30 were applied to the regulatory mapping, system card, model card, data governance, SOW and validation approach. Regulatory statements I could not verify are marked "to verify" rather than asserted.
- Fixes 27 to 29 (SOP text and the corpus generator) are in the corpus pass, not here.

## Not fixed, by design or by scope

- Items in the audits that need real users, a real plant, an independent QA reviewer or a hosted CI run cannot be closed from this repository.
- An electronic signature in the app is out of scope; the position is that the QMS signs.
