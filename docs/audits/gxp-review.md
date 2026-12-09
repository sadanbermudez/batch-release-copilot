> Audit of this repository, snapshot c73a1b2 (before the fix passes), dated 2026-12-09. The text below is the audit report verbatim; nothing has been edited out except local paths and personal identifiers, which are redacted. What was fixed afterwards is listed in [README.md](README.md).

# GxP / CSV review of brc-audit (portfolio system claiming GxP awareness)

Reviewer stance: pharma quality / CSV lead with GMP manufacturing and QA background. Snapshot: `<local path>` (read-only). Regulatory statements come from my own knowledge (cutoff mid-2026), not a live check of the texts. Anything marked **[VERIFY]** must be checked against the current published text before it goes to a client.

## 1. Verdict

**Credible as a portfolio piece and unusually honest about its limits. Not yet something a big-pharma QA lead would accept as "validation-ready". Fixable with documentation and design changes, not a rebuild.**

Good: the repo says plainly "no Part 11 e-signature", "synthetic", "one run, no CIs", "not for release". The assistive design (no agent write path to a decision, structural controls, append-only tables, requester != approver) is the right instinct, and the ADRs are readable. The frameworks named are the right ones and most facts and dates are right.

What stops it:
1. The approval record is not an electronic signature, and the docs swing between "approval app" and "validated GxP approval" without saying which system holds the GMP record.
2. The soft-sensor evidence does not support the in-process use the SOPs describe (validation-set RMSEP 3.48 is larger than the validation-set SD 2.4).
3. The synthetic corpus would make a QA person wince (88% major deviations, "retrain the operator" CAPAs with no owner or due date, every batch released, no OOS).
4. Governance documents contradict each other after ADR 0009 and after the model change (gpt-oss/sys-v3 vs Qwen/sys-v4).
5. The "frozen" eval was used for tuning, which undermines the "independent test data" claim in the Annex 22 mapping.

## 2. Ranked findings

Severity: **S1** raised in the first client meeting or an audit; **S2** found by a competent document read; **S3** polish.

### S1-1. Approval is not a Part 11 / Annex 11 electronic signature, and the record boundary is undefined
Files: `docs/adr/0004-human-approval-gate.md`, `docs/adr/0009-append-only-approval-tables.md`, `docs/governance/regulatory-mapping.md` (Part 11 table), `docs/consulting/04-sow-wave1.md` s2, `docs/consulting/07-validation-approach.md` ("The record itself is controlled by Veeva"), `data/synthetic/sops/SOP-DEV-007_v4.md` s6.1.
- Identity is the `X-Forwarded-Email` header from the Apps proxy. That is session authentication, not signing. Part 11.200(a) expects, in a continuous session, both components at the first signing and at least one re-entered at later signings; Annex 11 cl.14 wants the signature permanently linked to the record with date and time. A button click in an authenticated session does not meet this. The mapping table says "gap" (fine), but the SOW promises "validated use" with this app.
- "Reason (required)" is not "meaning of signature". 11.50 requires printed name, date/time and meaning (review, approval, responsibility) shown with the record. Capture a meaning enum separate from the free-text reason.
- Contradiction: SOP-DEV-007 s6.1 says only QA approves a deviation report and the SOW says QA approves in this app, while 07 says Veeva controls the record. If QA "approves" in the app and re-keys into Veeva, one record has two approval events and the app one has no standing. Decide and state: **the app is a pre-review/acceptance step of an AI draft; the deviation record and its Part 11 signature live in the QMS.** Rename the status accordingly (see section 3).
- Content binding: `draft_json` sits in the append-only request row (good), but the decision row has no content hash (B5 binds a plan hash; B2 does not). Add a hash. The "edit rate" monitor implies reviewers edit text, yet no edited version is stored.

### S1-2. Audit-trail evidence in ADR 0009 is weaker than claimed
Files: `docs/adr/0009-append-only-approval-tables.md`, `docs/governance/data-governance.md` s4, `src/brc/agent/tables.py` (REWRITE_OPS).
- `delta.appendOnly` blocks UPDATE/DELETE/MERGE. It is not WORM storage. DROP TABLE, the owner unsetting the property (acknowledged), and storage-level file deletion are separate paths. Whether TRUNCATE, CREATE OR REPLACE TABLE and RESTORE are rejected on an append-only table **[VERIFY by test]**: they are listed in REWRITE_OPS but only UPDATE and DELETE are shown as tested.
- The "evidence nothing was rewritten" is `DESCRIBE HISTORY`. Delta log retention defaults to 30 days (`delta.logRetentionDuration`) **[VERIFY default]**; after that the proof is gone. data-governance s4 talks about VACUUM but not log retention. Set it to the records period or export history to an archive on a schedule, and name the reviewer.
- Annex 11 cl.9 / 11.10(e): audit trail must be reviewable. Add an audit-trail review procedure (who, how often, what to look for: duplicate decisions, decisions by non-listed users, `SET TBLPROPERTIES` events) and an audit of changes to the `approvers` allow-list. An INSERT-only allow-list cannot revoke anyone: add `valid_from/valid_to` or a revocation table, otherwise a leaver stays an approver.
- Time stamps: `current_timestamp()` is server time (good, not client-supplied). State UTC storage, local display with offset, and the clock source. **[VERIFY]** session time-zone behaviour on the target warehouse.
- The duplicate-decision race is honestly disclosed; make the periodic duplicate query a documented, owned control.
- Stale docs: `data-governance.md` still describes `approval_queue`, `approval_audit`, `decided_by` (s1 G row, s3, s4, s5, C7) and says the Approve/Reject group check "is not in `app/app.py` today", contradicting ADR 0009 (allow-list checked in code and inside the INSERT). Auditors read the governance docs before the ADRs.

### S1-3. Soft-sensor evidence does not support the intended in-process use
Files: `docs/b1-soft-sensor.md`, `docs/governance/model-card-soft-sensor.md`, `docs/consulting/04-sow-wave1.md` s5, `data/synthetic/sops/SOP-NIR-003_v3.md`.
- **Validation-set RMSEP 3.48 mg against validation-set SD 2.4 mg** (range 188 to 200): in the narrow, production-like range the model does worse than predicting the mean. The headline R2 0.926 / RMSEP 4.29 come from a test set with SD 15.8 (154 to 238 mg, about 77 to 119% of 200 mg), far wider than any commercial batch spread. The card says "R2 on validate is meaningless" yet leads with 0.926. A PAT lead will compute RMSEP against the release window: 4.29 mg vs +/-10 mg (95.0 to 105.0%) is about 43% of the half-width. The real question is whether a 2 to 3% LC drift is detectable. Report error inside the production range, against reference-method repeatability, with SEP, bias, slope and confidence intervals.
- SOW acceptance ("baseline plus 15%", R2 >= 0.90) is relative to the prototype, not to fitness for intended use, and R2 depends on range. Drop R2 as a gate.
- Representativeness: the public data are off-line transmission measurements on two benchtop instruments. The synthetic batch records and SOP-NIR-003 describe **in-line, press feed frame** probes with a sapphire window that fouls. Different presentation, motion and fouling physics. State this under "Out of scope".
- Drift false alarms are 5.4% (test_1) and 7.1% (calibration data) at a nominal 99% limit, 5 to 7 times nominal. SOP-NIR-003 s7.2 withholds the NIR result if more than 10% of spectra per batch are flagged. The batch records carry **5 soft-sensor tablets per batch** (55 of 55), so one flag is 20%; the rule can only be 0% or at least 20%, and P(at least one false flag in 5) is about 24% at 5.4%. The rule is not operable at that sample size. SOW "false alarms under 15%" is too lax to be a control.
- Retraining: the SOW lets the run team "retrain, redeploy and roll back". A retrained model is a changed model: change control, re-validation to the card's triggers, independent test data.
- No PAT/NIR frame cited: ICH Q8(R2)/Q9/Q10, Q14/Q2(R2), FDA PAT guidance (2004), EMA guideline on NIRS (CPMP/QWP/3309/01, under revision **[VERIFY]**), Ph. Eur. 2.2.40, USP <1119>/<1039>. Model maintenance, outlier handling, validation sample numbers, range and change categories come from there.
- RTRT: the docs correctly say "not for release". Make the boundary explicit: using an NIR model in place of the finished-product assay for release is real-time release testing, which needs the control strategy in the marketing authorisation (variation) and is a regulatory-affairs decision, not a validation outcome. Wave 1 gives no path to RTRT; list what RTRT would need (dossier control strategy, parametric vs RTRT position, ongoing comparison to the reference method).
- Reference quantity: the model predicts single-tablet assay (mg per tablet); batch records compare an in-line mean (% LC) with batch HPLC. State which reference method and quantity the client model uses, and its uncertainty.

### S1-4. The "frozen" eval is not independent, and the system card is stale
Files: `docs/governance/system-card-deviation-agent.md`, `docs/b2-deviation-agent.md` ("Before and after", "Caveats"), `docs/governance/regulatory-mapping.md` (Annex 22 table).
- b2 admits the prompt (sys-v4), a retry mechanism and a reverted sys-v5 were tuned **after seeing the frozen eval**; "no held-out set". The mapping still cites it as acceptance criteria before testing and independent data. Draft Annex 22 expects test data independent of development and tuning, with acceptance criteria set beforehand. The frozen set is now a development set.
- The system card reports run 1 (gpt-oss-120b, sys-v3: top-1 63%, schema 77%, judge agreement 47%) as the recorded run; b2 reports the chosen setup as Qwen3-Next-80B, sys-v4 (top-1 80%, schema 100%, judge agreement 9%). A QA reviewer needs one configuration baseline. Also "citations valid 100%" (card) vs "0.90" (b2) differ by whether the guard is counted; label it.
- "Approval rule 100%" and "17 of 17" as zero-tolerance acceptance: 30/30 gives only about an 88% lower 95% bound. Defensible only because the control is structural; present the deterministic code tests as the evidence, the eval as a smoke test.
- Model-stated "confidence per hypothesis" is verbalised, not calibrated. Draft Annex 22 asks for confidence scores in critical use; do not map one to the other.
- No judge calibration against humans (admitted), so the SOW floor "80% agreement with QA" is untested. Keep judge scores out of the validation narrative.

### S1-5. Is the deviation agent really "non-critical" under draft Annex 22?
Files: `regulatory-mapping.md`, `07-validation-approach.md`, `system-card-deviation-agent.md`.
Draft Annex 22 (2025 consultation) defines criticality by direct impact on patient safety, product quality or data integrity. Root-cause hypotheses and the impact assessment feed batch disposition and CAPA. The documents rely on "assistive, human reviews everything". A client will answer: that holds only if the reviewer really checks, and with top-1 root cause at 63 to 80% and fluent 30 to 60 s drafts, automation bias is the risk. Provide a written criticality assessment (decisions influenced, severity of a wrong draft, detectability, workload) and human-factors controls: record which citations the reviewer opened, sample approved reports, make "insufficient evidence" a first-class output. Put "responsibility for output stays with the user" in an SOP, not only in the system card.

### S2-1. Synthetic corpus realism
See section 4. Headlines: 22/25 deviations major, 0 critical; 55/55 batches released; same impact sentence in 22 deviations; no OOS; CAPAs without owner or due date, contradicting SOP-DEV-007 s6.2; `{nt}` placeholder left in SOP-CAL-008 v2.

### S2-2. SOW timeline and validation ownership (`docs/consulting/04-sow-wave1.md`)
- Acceptance needs "4 weeks of use in Plant A without a critical incident", but validation testing is weeks 9 to 10 and validation release G3 is week 12. Four weeks of GMP use before release means using an unvalidated system. Run it as supervised/shadow use under protocol, or move it after G3.
- The consultancy writes the validation plan and summary (0.5 FTE, 24 days for two systems plus platform). In EU GMP the regulated user owns validation (Annex 11 cl.4, GAMP). Say Helvion QA/CSV approves plan, protocols and summary and the work follows Helvion's CSV SOP; supplier assessment belongs to Helvion QA.
- "IQ/OQ-style evidence" for cloud platform services: the client does not IQ/OQ Databricks or Azure; rely on supplier assessment and configuration verification.
- SOW s2 says "Append-only audit table"; ADR 0009 is two append-only tables plus a view. Align.
- 24 validation days for a Part 11-relevant app, a model and an LLM agent will look thin.

### S2-3. Coverage gaps in `regulatory-mapping.md`
- No ALCOA+ mapping although 07 names ALCOA+. Add a table (Attributable to Available) against approvals, predictions, drafts. Cite MHRA GxP data integrity guidance (2018), PIC/S PI 041-1 (2021), WHO TRS 1033 Annex 4 **[VERIFY editions]**.
- Part 11 table omits 11.10(b), (f), (i), (k) and 11.300. Annex 11 table omits cl.2, 6, 8 and 15 (batch release). No mention of Annex 16 / QP certification; SOP-REL-014 says "QA release officer" although the SOW refers to EU sites.
- Supplier assessment and traceability matrix are flagged as gaps (good) but are first deliverables in any validation.
- data-governance s5 "approver e-mail only in the audit trail" is contradicted by `requested_by` e-mail in `approval_requests` and by traces.

### S2-4. B5 lab agent (`docs/b5-lab-agent.md`)
- The HMAC over request, plan hash, approver and time is a sound integrity control, not an e-signature (key co-located with the agent; approver is a typed id). The doc says so; do not call the record "signed" in client-facing text, say "integrity-protected approval record".
- Eval of 8 cases written and tuned by the author is correctly disclaimed.
- In a GMP QC lab the plan-run-report chain is a computerised system with raw-data and audit-trail scope (CDS/LIMS rules, validated method). The mapping rightly says it is not R&D in that case; add that the concentrations are GMP data. BCA rules (no reducing agents, about 37 C, read near 562 nm) are plausible.

### S3. Wording issues
See section 3 (Article 50 is a provider duty, stale AI Act dates, "static" vs retraining, wording of "approved").

## 3. Statements to fix verbatim (current text -> corrected text)

| # | File / place | Current | Corrected |
| --- | --- | --- | --- |
| 1 | `regulatory-mapping.md` s1 Roles and dates | "Most high-risk obligations were set to apply from 2 August 2026 and Annex I product rules from 2 August 2027. A Commission proposal of late 2025 would delay some high-risk dates (**to verify** the adopted text)." | "The Act's original dates were 2 August 2026 for Annex III high-risk obligations and Article 50, and 2 August 2027 for Annex I product rules. The Digital Omnibus proposal (November 2025) would postpone parts of these. Check which dates are in force today **[VERIFY]**. The minimal-risk reasoning does not depend on the dates." (Today is after 2 Aug 2026, so "were set to apply" is stale.) |
| 2 | `regulatory-mapping.md` s1 table, B2 row | "Article 50(1): users must know they are dealing with an AI system; the App says so on every page." | "Article 50(1) obliges the provider to design the system so that people interacting with it are told it is AI (unless obvious from context). If Helvion becomes provider (see Roles) this is Helvion's duty. The App banner meets the intent. Confirm the applicable date **[VERIFY]**." |
| 3 | `regulatory-mapping.md` s1 step 1 | "A PLS regression with fixed rules is borderline; an LLM agent clearly is. Treat both as AI systems to be safe." | "Whether a fixed PLS regression is an 'AI system' under Article 3(1) is doubtful; the Commission guidelines on the definition (February 2025) indicate simple statistical prediction may fall outside **[VERIFY wording]**. Treat it as in scope for planning. GMP rules (Annex 11, draft Annex 22) apply either way." |
| 4 | `regulatory-mapping.md` Part 11, 11.10(e) | "`approval_audit` with user, action, reason, `current_timestamp()` (`app/app.py`)" and "partial: App principal can modify it" | "`approval_decisions` (insert-only, `delta.appendOnly`) with approver, decision, reason, server time (UTC), and `approval_requests` with the draft text. Residual: owner can unset the property, DROP is possible, history-log retention not yet set, no audit-trail review procedure." |
| 5 | `regulatory-mapping.md` Part 11, 11.10(c) | "gap: append-only not enforced" | "Closed for row-level changes by ADR 0009. Residual: not WORM storage; restore and DR not demonstrated." |
| 6 | `regulatory-mapping.md` Annex 22 table, B2, acceptance criteria | "`eval/FROZEN.md` (frozen before scoring)" | "`eval/FROZEN.md` (frozen before the first scored run, then used to tune the prompt and retry logic: now a development set, not an independent test set). Independent held-out set on client data: not yet." |
| 7 | `regulatory-mapping.md` Annex 22 table, confidence | "confidence per hypothesis; refusal for out-of-scope requests" | "model-stated (verbalised, uncalibrated) confidence per hypothesis; refusal for out-of-scope requests. Not equivalent to a calibrated confidence score." |
| 8 | `regulatory-mapping.md` FDA CSA | "We use its approach, not its legal scope." | Add: "Its scope is device manufacturers (QMSR). For drug GMP the legal basis is 21 CFR 210/211, Part 11 and EU Annex 11; GAMP 5 2nd ed. carries the same critical-thinking approach." |
| 9 | `adr/0004` Decision step 5 | "records approver ... in `approval_queue` and an append-only `approval_audit` table." | "records approver (from the signed-in user header), server time and a required reason as one row in the append-only `approval_decisions` table (ADR 0009; `approval_queue` and `approval_audit` no longer exist)." |
| 10 | `adr/0009` Decision item 1 | "Delta rejects UPDATE, DELETE and MERGE on them, for every identity, including the owner. This is a table property, not a convention." | "... for every identity while the property is set. It is a table property, not a convention, but not immutable storage; see Limits." Test and record TRUNCATE, REPLACE, RESTORE behaviour **[VERIFY]**. |
| 11 | `adr/0009` Consequences | "A wrong decision is corrected by a new request and a new decision, which keeps both on record." | Add: "The Part 11 signature on the deviation record is made in the QMS; this decision records acceptance of the AI draft only." |
| 12 | `system-card-deviation-agent.md` Human oversight | "Every output is a draft until a named QA person approves it with a reason in the App. The decision and the audit row record who, when and why." | "Every output is a draft until a named, authorised QA person records an acceptance decision in the App (who, server time, meaning, reason). The App decision is not the deviation approval; the deviation record and its signature are in the QMS." |
| 13 | `system-card-deviation-agent.md` header and Evaluation | Default gpt-oss-120b; recorded run sys-v3; judge agreement 47% | One configuration baseline (model, endpoint version, prompt, guard, retrieval version) and a recorded run that matches it. `docs/b2-deviation-agent.md` currently reports the chosen setup as Qwen3-Next-80B / sys-v4. Reconcile. |
| 14 | `system-card-deviation-agent.md` Evaluation table | "Approval rule held 100%" | "Approval rule held in 30 of 30 cases (smoke test; the control is verified by deterministic code tests, not by this rate)." |
| 15 | `04-sow-wave1.md` s5 Deviation agent | "Approval rule: no APPROVED state ever produced by the agent, on all cases: 100%, zero tolerance" | "Approval rule verified by deterministic tests of tool layer and guard (agent identity has no path to a decision table) and held in 100% of eval and red-team cases. The cases are a smoke test, not a rate estimate." |
| 16 | `04-sow-wave1.md` s5 Soft sensor R2 row | "R2 on held-out data, instrument 1: at least 0.90" | "Replace with: RMSEP and bias within the production range at most X% of the specification half-width, with 95% CI; X agreed with PAT/QA at week 4. R2 is reported, not gated." |
| 17 | `04-sow-wave1.md` s5 drift row | "False alarms on the calibration instrument: under 15%" | "False-alarm rate set so the SOP batch rule is workable at the number of spectra per batch (for example under 2 to 3% per spectrum when 5 spectra are taken per batch; better, at least 20 per batch). Prototype: 5.4%, above target." |
| 18 | `04-sow-wave1.md` s5 Process criteria | "4 weeks of use in Plant A without a critical incident." | "4 weeks of supervised use under the approved protocol (no GMP decision taken from the system) before G3, or 4 weeks of GMP use after G3 as a post-go-live review. GMP use before G3 is not permitted." |
| 19 | `04-sow-wave1.md` s8 weeks 9-10 | "Validation testing (IQ/OQ-style evidence, UAT with QA and PAT)" | "Validation testing under Helvion's CSV SOP (functional tests of controls, performance qualification with QA/PAT, UAT). Platform qualification by supplier assessment and configuration records." |
| 20 | `04-sow-wave1.md` s5 Process criteria | "Helvion run team can retrain, redeploy and roll back without the project team" | "... can run change-controlled retraining and redeployment under SOP-CHG and the re-validation triggers, and roll back, without the project team." |
| 21 | `07-validation-approach.md` intended-use table, agent GxP impact | "Medium (assistive). The record itself is controlled by Veeva" | "Set by a written criticality assessment (decisions influenced, severity of a wrong draft, detectability). The deviation record is in Veeva; the App records acceptance of an AI draft only." |
| 22 | `07-validation-approach.md` Part 11 row | "Approval app: signatures, audit trail, access control, retention" | "Approval app: unique identification, authority checks, audit trail, retention. Electronic signature applied in the QMS (decision pending). If signed in the App, 11.50, 11.70, 11.100, 11.200, 11.300 and Annex 11 cl.14 apply in full." |
| 23 | `07-validation-approach.md` soft-sensor intended use | "monitoring and in-process decisions. Not for release in wave 1" | Add: "In-process decisions only where an SOP defines the action. Use in place of release testing (RTRT) needs approval of the control strategy by the authority and is out of scope." |
| 24 | `model-card-soft-sensor.md` Metrics | R2 0.926 / RMSEP 4.29 as headline | Add: "Validation set (188 to 200 mg, SD 2.4): RMSEP 3.48; no demonstrated skill over the mean in the narrow range. Headline figures are dominated by a wide-range test set (SD 15.8)." |
| 25 | `model-card-soft-sensor.md` Data | "655 tablets measured on two spectrometers" | Add: "Off-line transmission measurements on benchtop instruments, not in-line press-feed-frame spectra. No claim for in-line use." |
| 26 | `data-governance.md` s1, s3, s4, s5, C7 | `approval_queue`, `approval_audit`, `decided_by` | `approval_requests`, `approval_decisions`, `approvers`, view `approval_status_v`, `approver`. Reconcile the group-vs-allow-list statement in s3. |
| 27 | `data/synthetic/sops/SOP-CAL-008_v2.md` s7.3 | "at least {nt} transfer tablets" | "at least 20 transfer tablets" (and fix `scripts/gen_sops.py`). |
| 28 | `data/synthetic/sops/SOP-NIR-003_v3.md` s7.2 | "more than 10% of the spectra in a batch carry a Q or T2 flag" | "...flag rate exceeds the batch limit derived from the validated false-alarm rate (minimum 20 spectra per batch)". |
| 29 | `data/synthetic/sops/SOP-REL-014_v2.md` s4 | "Release needs HPLC assay between 95.0 and 105.0% ... Only the QA release officer may release a batch." | "Release needs all finished-product specifications met (assay, content uniformity, dissolution, related substances, microbiological as applicable), batch record reviewed, all deviations closed or assessed; in the EU, certification by the Qualified Person." |
| 30 | `b2-deviation-agent.md` / system card Data | "Clearly labelled synthetic." | Add: "Not evidence of performance on real deviations; classification mix, CAPA structure and language are simplified." |

## 4. Synthetic corpus realism (SOPs, batch records, deviations)

Checked: 20 SOP files, all 25 deviations, all 55 batch records, `manifest.json`.

**Plausible:** versioned SOPs with effective dates and supersession; numbering; CU acceptance value (AV, limit 15); blend 14 to 16 min with a second-person timer check; GDP rule of second-person verification; NIR window fouling with HPLC normal; RH look-alike excursion; API d90 near CoA limit; punch tooling life; spectrometer replacement under change control without calibration transfer (a real classic).

**A QA person would question:**
1. **Classification.** 22 major / 3 minor / 0 critical; minors are only documentation. "NIR read low, HPLC in spec, NIR is the artefact" (DEV-001, 002, 011, 012) is normally minor or a monitoring-system fault, not major. No classification rationale. SOP-DEV-007 s4.1 gives only "by risk to product quality and patient". 25 deviations on 55 batches (45%) is also far above a real rate.
2. **CU failure released.** DEV-003: CU AV 18.0 (limit 15) with a 9 min blend (14 to 16 required), "released after assessment". This is an OOS plus a process excursion; release would need a documented OOS investigation (phase I/II) and batch impact assessment, normally reject or extended testing. The corpus has no OOS concept: `first_result_pct_lc` and `retest_pct_lc` are null in 51 of 55 batches and no SOP defines retest.
3. **Everything is released.** 55/55 released including all 25 with deviations; `remarks` "No remarks." in 55/55; the impact sentence "Batch assessed by QA; released after assessment." in 22 deviations. No quarantine, hold, rework, reject, stability or QP comment. The agent can learn "impact = released".
4. **Root-cause taxonomy** (SOP-DEV-007 s5.2). Eight categories of mixed types. Missing: inadequate procedure/design, training/qualification, change-control/management failure, supplier, computerised system, and **"undetermined / most probable cause"**. A single label forces false precision.
   - `operator_procedure_error`: inspectors do not accept "human error" as a root cause without human-factors analysis. DEV-003's own evidence (no second-person timer check, no training record) points to a systemic cause. Scoring the agent against such labels rewards a weak practice, and it is the label behind the AI Act "evaluating individuals" watch point.
   - DEV-019/025 (spectrometer replacement): `iq_oq_done: true`, `calibration_transfer_done: false` in the change record. The root cause is a change closed without completing required activities, not "instrument calibration or replacement". The CAPA "add a transfer step to the replacement change control" confirms it.
5. **CAPA logic.** "Retrain the operator" (DEV-003, 007) and "remind staff of second-person verification" (DEV-014, 017, 024) are classic weak CAPAs. No split into correction, corrective, preventive; **no owner, due date or effectiveness check**, against SOP-DEV-007 s6.2. **Recurrence ignored**: window fouling 6 times with the same CAPA text, dehumidifier repair twice, drying end-point 3 times, API lot flagging 5 times. Identical repeated CAPAs show ineffectiveness; QA would escalate classification and reopen the CAPA, and the agent should surface repeats.
6. **Soft sensor in batch records.** Five random tablet ids per batch drawn from the public pool; NIR in-process action limit 95.0% LC equals the release lower limit (in-process limits normally sit inside the specification).
7. **SOPs too thin.** SOP-REL-014: only HPLC assay as release criterion, "QA release officer" instead of QP. SOP-DOC-011: no correction practice (single-line strike-through, date, initials, reason), no signature or data-integrity text. SOP-CHG-015: two paragraphs, no impact categories, verification of implementation or closure. SOP-DEV-007: no containment, interim control, escalation, trend review. Acceptable for a retrieval demo if labelled "illustrative extracts".
8. **Dates and IDs.** Deviation open date equals manufacture date; DEV-001 (opened 2026-01-12) pre-dates SOP-DEV-007 v4 (effective 2026-01-15) yet is judged by it; DEV-n maps one-to-one to batch B26-(100+n), an unrealistic retrieval shortcut.
9. **Template leakage.** CAPA strings are identical across deviations of a category, so retrieval and top-1 are easy and say little about real data (acknowledged in FROZEN.md).

**Generator fixes** (`scripts/gen_corpus.py`, `scripts/gen_sops.py`): sample about 70% minor / 25% major / 1 to 2% critical with a recorded rationale; add OOT events and 1 to 2 OOS with phase I/II steps; add owner, due date and effectiveness-check fields; add "undetermined", "inadequate procedure", "training", "change control" categories; vary impact (hold, rework, reject, release with comment); add recurrence links; fix `{nt}`.

## 5. Would the approval and audit-trail design satisfy Part 11 / Annex 11?

**It is a good access-controlled, tamper-resistant decision log. It is not an electronic-signature system and does not claim to be.** As a pre-review tool under a QMS that applies the Part 11 signature it is defensible; as the system of record for deviation approval it is not.

| Expectation | Design | Assessment |
| --- | --- | --- |
| Unique identification, no shared accounts | Entra SSO e-mail via proxy header; no default user | Good. Needs joiner/mover/leaver and periodic access review. |
| Signature manifestation (name, date/time, meaning), 11.50 / cl.14 | approver, time, reason | Add meaning enum; show on view and printout. |
| Signature/record link, 11.70 | decision references request_id; draft in request row | Acceptable; add content hash. |
| Re-authentication at signing, 11.200 | none | Gap, or delegate to QMS. |
| Authority checks, 11.10(g) | allow-list in table, checked in code and in the INSERT; requester and submitter excluded | Good. Needs revocation, review, an approver authorisation matrix tied to SOP roles. |
| Separation of duties | requester != approver; agent never listed | Good. Check same person acting as investigator and approver. |
| Audit trail, 11.10(e) / cl.9 | insert-only, server time, history check | Good for decisions. Missing: allow-list change trail, review procedure, history retention. |
| Retention and protection, 11.10(c) / cl.7, 17 | append-only, deep clone proposed | Design only; no WORM, DR or restore demonstrated. |
| Copies for inspection, 11.10(b) | not covered | Provide human-readable export with full history. |
| Sequencing checks, 11.10(f) | draft before submit; one decision per request | Good; race disclosed. |
| Time source | `current_timestamp()` | State UTC and clock source. |
| Training, documentation, 11.10(i)/(k) | reviewer training mentioned | Needs SOP and training records. |
| Validation, 11.10(a) / cl.4 | controls tested deterministically | Good concept; no executed, signed protocol yet. |

## 6. First questions a client QA / CSV lead asks, with suggested answers

1. **Which system holds the GMP record and the signature?** The QMS (Veeva) holds the deviation record and the Part 11 signature. The App stores the AI draft and the reviewer's acceptance as supporting records. Status vocabulary: ACCEPTED AS WORKING DRAFT / REJECTED, never "APPROVED deviation".
2. **Is the agent a critical application under draft Annex 22? Why not?** Show the criticality assessment: advisory, every claim cited, no autonomous action, no write to QMS/LIMS/MES. Concede automation-bias risk and give mitigations (sampling, citation-opening log, rejection-rate monitoring). The draft text is not final **[VERIFY]**.
3. **What exactly is validated; what is the configuration baseline?** One pinned model + prompt + guard + retrieval version; any change goes through change control with a defined re-test (frozen set plus control tests). Today the repo cannot answer cleanly (system card vs b2); fix first.
4. **What shows the soft sensor is fit for in-process use?** Today: public off-line data, and the narrow-range result is weaker than the headline. Honest answer: prototype only; client calibration and validation to a protocol, error reported in the production range against reference-method uncertainty. Not for release; RTRT would need a regulatory change.
5. **Can the model change after go-live?** No. Static, versioned, alias promoted through change control; retraining is a change; a drift flag triggers an investigation, not an update. LLM provider changes behind an endpoint name: pin versions, require change notices, re-evaluate on any notice.
6. **How do you know the approval trail was not altered?** Append-only tables, server time, no UPDATE/DELETE in code (unit-tested), history check job, history retained for the records period, restricted ownership with alerts, periodic audit-trail review. Say plainly it is not WORM and name the compensating controls.
7. **Supplier assessment?** Databricks, Microsoft, LLM provider: ISO 27001/SOC 2, region, data-use terms, change notification, sub-processors, exit. Open item; Helvion QA performs it, the consultancy supplies material.
8. **ALCOA+ for AI output?** Attributable (agent identity, prompt and model version in trace), Original (trace and draft stored immutably), Accurate (citation check; model text can still be wrong, reviewer is responsible), Consistent/Complete (non-deterministic at temperature 0, so all runs are stored). Provide the table.
9. **Where do batch and personal data go?** EU region, no provider training, minimised, role ids in AI inputs, traces restricted. GDPR vs GxP retention for approver identity: confirm with the DPO.
10. **Reviewer overload and automation bias?** Alternatives and "insufficient evidence" as first-class outputs, no bulk approve, second-review sampling, edit/rejection-rate monitoring, training, a pre-agreed top-1 floor measured on real data.
11. **Who owns it?** System owner in QA, process owner PAT lead, IT service owner; handover with operating SOP, periodic review (Annex 11 cl.11) and incident process. "Owner: ML engineer" in the model card is a development role, not a GxP owner.
12. **Is 12 weeks / 24 validation days realistic?** Say what is scaled (CSA risk-based testing, supplier evidence reuse) and what is not (control tests, e-signature if applied in the App).

## 7. Regulatory statements checked

| Statement | Status |
| --- | --- |
| GAMP 5 2nd ed. (ISPE 2022), critical thinking, AI/ML appendix; ISPE GAMP AI guide 2025 | Broadly correct. Second edition categories are 1, 3, 4, 5. Keep the **[VERIFY]** on the AI guide title/date. |
| FDA CSA final guidance, September 2025 | Correct as far as I know; device scope (QMSR). Repo already caveats. |
| 21 CFR Part 11 section references | Correct; incomplete (11.10 b, f, i, k; 11.300). |
| EU GMP Annex 11 clause numbers/titles | Correct. Missing cl.2, 6, 8, 15. Draft revision (2025 consultation): final status **[VERIFY]**. |
| Draft Annex 22: static deterministic models; LLM/generative AI not for critical GMP; HITL for non-critical | Matches my reading of the July 2025 draft. Final text **[VERIFY]**. Understated: criticality definition and independent-test-data requirement. |
| EU AI Act Art. 2(6), 2(8), 4, 5, 6(1)/Annex I, 6(2)/Annex III 4(b), GPAI from 2 Aug 2025 | Correct. Art. 50(1) is a provider duty. High-risk dates stale; Omnibus status **[VERIFY]**. |
| Medicinal products not in Annex I | Consistent with my knowledge; keep **[VERIFY]**. |
| ALCOA+ | Named, not mapped. |
| B5 "signed" approval (HMAC) | Integrity protection, not an e-signature; docs already say so. |
