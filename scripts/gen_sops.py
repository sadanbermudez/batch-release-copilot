"""SOP definitions for the synthetic corpus. Imported by gen_corpus.py.

Each SOP: id -> dict(title, versions=[(ver, effective_from, effective_to_or_None, params)], sections).
Section text uses {param} placeholders so a superseded version can differ in a few values.
Params are substituted until no placeholder is left (a param may itself contain a placeholder);
render() fails if any `{name}` survives, so template leakage cannot reach the corpus.

These are illustrative extracts, not complete SOPs.
"""
import re

NOTICE = "SYNTHETIC — created for demonstration. Fictional company, product and data."
_PH = re.compile(r"\{[a-z_]+\}")

SOPS = {
    "SOP-NIR-003": dict(
        title="At-line NIR measurement of tablets (soft sensor)",
        versions=[
            ("v2", "2025-03-01", "2026-04-01", dict(
                clean_n=5,
                flag_rule="If 3 or more of the 5 tablet spectra of a batch carry a Q or T2 flag at the 99% limit, "
                          "the NIR result for that batch is not used.")),
            ("v3", "2026-04-01", None, dict(
                clean_n=2,
                flag_rule="A tablet whose spectrum carries a Q or T2 flag at the 99% limit is measured once more. "
                          "If 2 or more of the 5 tablet spectra are still flagged, the NIR result for that batch "
                          "is not used. (In validation about 5% of in-specification tablets were flagged, so a "
                          "batch with good product is withheld about 3% of the time; one flag alone is expected "
                          "and is not a deviation.)")),
        ],
        sections=[
            ("1", "Purpose", "This SOP defines the at-line near-infrared (NIR) measurement used as the tablet "
             "assay soft sensor on Line 1 and Line 2. Tablets are taken from the press chute and measured in "
             "transmission on a benchtop spectrometer in the at-line booth next to the press. It is not an "
             "in-line probe."),
            ("5.1", "Sampling and measurement", "Five tablets per batch are taken (start, two in the middle, "
             "two at the end of compression) and measured in the tablet holder. The operator records the "
             "spectrometer id and the tablet ids in the batch record."),
            ("6.1", "Holder window inspection", "Before each batch the operator inspects the glass window of "
             "the tablet holder for powder film or scratches and records the result."),
            ("6.2", "Holder window cleaning interval", "The tablet holder window must be cleaned with "
             "isopropanol wipes at least every {clean_n} batches. The operator records the date and the "
             "number of batches since the last cleaning. A window not cleaned within this interval is a "
             "deviation."),
            ("7.1", "Use of NIR results", "The NIR assay is an in-process indication. It does not replace "
             "the HPLC release assay. Alert limit 97.0% and action limit 96.0% of label claim (inside the "
             "95.0 to 105.0% release specification). A mean below the action limit triggers a check of the "
             "holder window and the spectrometer before any process adjustment."),
            ("7.2", "Drift flags", "{flag_rule} QA is informed and the cause is investigated (window, "
             "instrument, material)."),
        ]),
    "SOP-GRN-001": dict(
        title="High-shear wet granulation",
        versions=[
            ("v1", "2024-06-01", "2025-09-01", dict(lod_max="2.5", binder_min=4)),
            ("v2", "2025-09-01", None, dict(lod_max="2.0", binder_min=5)),
        ],
        sections=[
            ("1", "Purpose", "This SOP describes high-shear wet granulation of the 200 mg tablet blend."),
            ("4.1", "Binder addition", "Binder solution is added over at least {binder_min} minutes at the "
             "set pump rate. Wet massing follows for 2 minutes."),
            ("5.1", "Granule moisture", "Wet granules go to fluid-bed drying (SOP-DRY-002). Dried granules "
             "are tested for loss on drying (LOD). The LOD limit is not more than {lod_max}%."),
            ("5.2", "Moisture excursion", "An LOD above the limit is a deviation. Check dryer records, room "
             "humidity and the lot data of the excipients before assigning a cause. Re-drying is a rework and "
             "is allowed once, under QA approval, within the validated drying conditions."),
        ]),
    "SOP-DRY-002": dict(
        title="Fluid-bed drying",
        versions=[("v2", "2025-05-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP describes drying of wet granules in the fluid-bed dryer."),
            ("4.1", "Set points", "Inlet air temperature set point is 60 °C, allowed range 55 to 65 °C. "
             "Drying ends when the outlet air temperature reaches 42 °C."),
            ("4.2", "Records", "The operator records the mean inlet temperature and the drying time. Alarms "
             "on inlet temperature below 55 °C must be acknowledged and written in the batch record."),
            ("5.1", "Verification", "The heater control loop is verified every 6 months. A failing loop is "
             "taken out of use until repaired."),
        ]),
    "SOP-CMP-004": dict(
        title="Tablet compression and tooling",
        versions=[
            ("v2", "2024-01-01", "2025-11-01", dict(punch_life="2,000,000")),
            ("v3", "2025-11-01", None, dict(punch_life="1,200,000")),
        ],
        sections=[
            ("1", "Purpose", "This SOP describes compression of the 200 mg tablet on the rotary press."),
            ("4.1", "Targets", "Target tablet weight 400 mg. In-process weight RSD must be not more than "
             "2.0%. Hardness target 8 to 12 kp."),
            ("5.1", "Tooling life", "A punch set is retired after {punch_life} tablets. The operator "
             "records the tablets compressed with the set in the batch record."),
            ("5.2", "Wear signs", "Rising weight RSD, picking or falling hardness at constant force "
             "indicate wear. Stop the press, segregate the tablets made since the last good IPC and inform QA."),
        ]),
    "SOP-BLD-005": dict(
        title="Blending",
        versions=[("v1", "2025-01-15", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP describes final blending of granules and lubricant."),
            ("4.1", "Blend time", "Blend for 15 minutes (allowed 14 to 16) at 12 rpm. The blender timer is "
             "set by the operator and checked by a second person."),
            ("4.2", "Records", "Actual blend time and speed are written in the batch record. A blend "
             "outside the allowed time is a deviation."),
        ]),
    "SOP-SMP-006": dict(
        title="Sampling of blend, granules and tablets",
        versions=[
            ("v1", "2024-03-01", "2026-02-01", dict(locs=5)),
            ("v2", "2026-02-01", None, dict(locs=10)),
        ],
        sections=[
            ("1", "Purpose", "This SOP defines how samples are taken for in-process and release tests."),
            ("4.1", "Blend sampling", "Blend samples are taken with a thief from {locs} defined positions "
             "of the blender. The positions are listed in the batch record."),
            ("4.2", "Tablet sampling", "Assay and uniformity samples are taken at the start, middle and "
             "end of compression. Each sample is labelled with the position and time."),
            ("5.1", "Out-of-specification results", "An OOS result is investigated under SOP-OOS-016. "
             "A sample taken at a position other than required is checked in phase I as a possible "
             "assignable sampling error."),
        ]),
    "SOP-DEV-007": dict(
        title="Deviation management",
        versions=[
            ("v3", "2025-06-01", "2026-01-15", dict(
                capa_rule="Each major or critical deviation needs a corrective and preventive action with an "
                          "owner and a due date.",
                close_days="30 working days")),
            ("v4", "2026-01-15", None, dict(
                capa_rule="Each CAPA action states its type (correction, corrective or preventive), an owner "
                          "role, a due date and an effectiveness check (criterion and date). Retraining alone "
                          "is not accepted as a corrective action for a procedure error.",
                close_days="30 calendar days; an extension needs QA approval")),
        ],
        sections=[
            ("1", "Purpose", "This SOP defines how deviations are reported, classified, investigated and closed."),
            ("4.1", "Classification", "Minor: no plausible impact on product quality or patient (for example "
             "a documentation lapse where the value is confirmed from another record, or an in-process "
             "indicator failure with release testing in specification). Major: possible impact on quality "
             "that needs investigation and batch impact assessment (for example a parameter or IPC out of "
             "limit, a confirmed OOS, a change closed with required activities missing). Critical: likely "
             "impact on patient safety, or the same failure in several batches or in released product. The "
             "rationale for the class is written in the report."),
            ("4.2", "Containment", "The batch is placed on hold until QA has assessed the impact. Other "
             "batches that may be affected are identified and held."),
            ("5.1", "Investigation", "The investigation starts within 2 working days and is closed within "
             "{close_days}. It must state evidence, a root cause category and the impact."),
            ("5.2", "Root cause categories", "Allowed categories: equipment_fouling_or_wear, "
             "instrument_calibration_or_replacement, raw_material_variability, "
             "process_parameter_excursion, environmental_conditions, operator_procedure_error, "
             "sampling_or_method_error, documentation_error, change_control_gap, undetermined."),
            ("5.3", "Undetermined cause", "If the evidence does not support one cause, record undetermined, "
             "list the most probable causes and the checks still open. Do not force a category."),
            ("5.4", "Recurrence", "Search the closed deviations of the last 12 months for the same cause. A "
             "recurrence means the earlier CAPA was not effective: the deviation is at least major and the "
             "earlier CAPA is reopened."),
            ("6.1", "Approval", "Only QA may approve or reject a deviation report. Tools and "
             "assistants may draft and propose; they may not approve. Every approval records approver, "
             "time and reason."),
            ("6.2", "CAPA", "{capa_rule}"),
        ]),
    "SOP-CAL-008": dict(
        title="NIR spectrometer verification, replacement and calibration transfer",
        versions=[
            ("v1", "2025-10-01", "2026-07-01", dict(
                rule="After a replacement the spectrometer is verified with 3 reference tablets. If the "
                     "assay agrees within 3%, the instrument may be used.")),
            ("v2", "2026-07-01", None, dict(
                rule="After a replacement the spectrometer must not be used for any decision until a "
                     "calibration transfer (for example piecewise direct standardisation) is done with at "
                     "least {nt} transfer tablets measured on both instruments and validated.", nt="20")),
        ],
        sections=[
            ("1", "Purpose", "This SOP covers verification, replacement and calibration transfer of the "
             "at-line NIR spectrometers."),
            ("5.1", "Routine verification", "Each spectrometer is verified every 3 months with the "
             "reference tablet set."),
            ("7.1", "Replacement", "A replacement, including a temporary loan unit, is handled under change "
             "control (SOP-CHG-015)."),
            ("7.3", "Use after replacement", "{rule}"),
            ("7.4", "Drift monitoring", "The soft sensor drift monitor (T2 and Q) is run on every batch. "
             "A flag rate near 100% on a new instrument shows that its spectra differ from the "
             "calibration set."),
        ]),
    "SOP-MAT-009": dict(
        title="Incoming materials and lot changes",
        versions=[("v2", "2025-08-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines release of incoming excipients and the API."),
            ("4.1", "Testing", "Each lot is tested for identity, LOD and particle size where relevant. "
             "Microcrystalline cellulose (MCC) moisture limit is 5.0%."),
            ("6.1", "Lot change", "The first batch made with a new lot of API, MCC or binder is marked "
             "as first-lot batch. Production applies enhanced in-process checks (hardness, LOD, "
             "dissolution) for that batch."),
            ("6.2", "CoA review", "A lot with a CoA value within 10% of a limit is flagged to "
             "production before use."),
        ]),
    "SOP-ENV-010": dict(
        title="Environmental monitoring of production rooms",
        versions=[("v1", "2025-02-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines limits and response for room conditions."),
            ("4.1", "Limits", "Granulation suite relative humidity 30 to 50%. Temperature 18 to 25 °C."),
            ("4.2", "Excursions", "A reading above the limit for more than 60 minutes during processing "
             "is logged as an excursion and linked to the batch."),
        ]),
    "SOP-DOC-011": dict(
        title="Good documentation practice",
        versions=[("v3", "2025-04-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines how GMP records are completed."),
            ("4.1", "Entries", "Entries are made at the time of the action, in indelible form, with "
             "initials and date."),
            ("4.2", "Second-person verification", "Critical entries (weights, set points, timers) are "
             "verified by a second person who signs at the time."),
            ("4.3", "Late entries", "A late entry is marked as such with the reason."),
            ("4.4", "Corrections", "A wrong entry is struck through with a single line so it stays legible, "
             "with initials, date and reason. Overwriting or correction fluid is not allowed."),
        ]),
    "SOP-CLN-012": dict(
        title="Equipment cleaning and verification",
        versions=[("v2", "2025-06-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines cleaning of product-contact equipment."),
            ("4.1", "Changeover", "After each batch the equipment is cleaned and visually checked."),
            ("4.2", "Cleaning verification", "Swab results must be below the acceptance limit before the "
             "next batch starts."),
        ]),
    "SOP-TRN-013": dict(
        title="Training and qualification of operators",
        versions=[("v1", "2025-01-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines training for operators."),
            ("4.1", "Qualification", "An operator works on a step only after training on the current "
             "SOP version is recorded."),
            ("4.2", "Procedure errors", "A deviation caused by a procedure error is analysed for its "
             "system causes (missing check, unclear instruction, training record) before retraining is "
             "proposed."),
        ]),
    "SOP-REL-014": dict(
        title="Batch record review and release",
        versions=[("v2", "2025-09-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines QA review of the batch record and certification of a batch."),
            ("4.1", "Release criteria", "All finished-product specifications met: assay 95.0 to 105.0% of "
             "label claim, content uniformity acceptance value not more than 15, dissolution not less than "
             "80% (Q) in 30 minutes, total related substances not more than 1.0%. Batch record reviewed. All "
             "deviations closed, or assessed with no impact on this batch."),
            ("4.2", "Authority", "The Qualified Person (QP) certifies the batch for release."),
            ("4.3", "Disposition", "Possible outcomes: release, release with QP comment, rework under an "
             "approved procedure, reject, or hold pending investigation."),
        ]),
    "SOP-CHG-015": dict(
        title="Change control",
        versions=[("v1", "2025-01-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines how changes to equipment, methods and documents are "
             "assessed, approved and closed."),
            ("4.1", "Assessment", "Each change is assessed for quality impact (minor or major) before it is "
             "made, and the required actions are listed."),
            ("4.2", "Effective date", "A changed document is effective only on the date stated in its "
             "header. The old version is marked superseded."),
            ("4.3", "Closure", "A change is closed only when every required action is done and verified. "
             "For an analytical instrument used with a chemometric model, the required actions include IQ/OQ "
             "and the model checks of SOP-CAL-008."),
        ]),
    "SOP-OOS-016": dict(
        title="Out-of-specification and out-of-trend results",
        versions=[("v1", "2025-07-01", None, dict())],
        sections=[
            ("1", "Purpose", "This SOP defines the investigation of out-of-specification (OOS) and "
             "out-of-trend (OOT) results."),
            ("4.1", "Phase I", "Laboratory investigation: analyst and supervisor check calculation, "
             "instrument, standards and sample handling, including sampling position. An OOS is invalidated "
             "only with a documented assignable cause."),
            ("4.2", "Phase II", "If no laboratory cause is found, a full investigation covers manufacturing "
             "and is run as a deviation (SOP-DEV-007). Retesting follows an approved plan; averaging away an "
             "OOS is not allowed."),
            ("6.1", "Out-of-trend", "A result inside the specification but outside the trend limits is an "
             "OOT. It is evaluated and recorded; it is a deviation only when a cause or an impact is found."),
        ]),
}


def _fill(text: str, p: dict) -> str:
    for _ in range(4):
        new = _PH.sub(lambda m: str(p[m.group(0)[1:-1]]) if m.group(0)[1:-1] in p else m.group(0), text)
        if new == text:
            break
        text = new
    left = _PH.findall(text)
    if left:
        raise ValueError(f"unfilled placeholder(s) {left}")
    return text


def render(sop_id, ver):
    d = SOPS[sop_id]
    for v, eff, end, params in d["versions"]:
        if v == ver:
            break
    p = dict(params)
    status = "current" if end is None else "superseded"
    head = [f"<!-- {NOTICE} -->", f"# {sop_id} {ver}: {d['title']}", "",
            f"- doc_id: {sop_id}", f"- version: {ver}", f"- status: {status}",
            f"- effective_from: {eff}", f"- effective_to: {end or 'open'}", ""]
    if status == "superseded":
        head.append(f"**This version is superseded since {end}. It applies to work done from {eff} to {end}.**\n")
    body = []
    for sec, name, text in d["sections"]:
        body.append(f"## {sec} {name}\n\n{_fill(text, p)}\n")
    return "\n".join(head + body), dict(doc_id=sop_id, version=ver, status=status,
                                         effective_from=eff, effective_to=end, title=d["title"])


def version_in_effect(sop_id, date):
    for v, eff, end, _ in SOPS[sop_id]["versions"]:
        if eff <= date and (end is None or date < end):
            return v
    return None
