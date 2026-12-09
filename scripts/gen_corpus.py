"""Deterministic generator for the synthetic corpus (seeded). Run: python scripts/gen_corpus.py

Writes data/synthetic/{sops,batches,deviations}/, data/synthetic/manifest.json and the DEV eval set
eval/dev/cases.jsonl. Held-out scenarios (eval/heldout/scenarios.json, and the owner's set in
eval/heldout/owner/scenarios.json when present) are written onto normal batches *after* the seeded
generation, so adding held-out or owner cases never changes the dev cases or the closed deviations.
Held-out cases go to eval/heldout/cases.jsonl (and eval/heldout/owner/cases.jsonl).

All content is fictional. The soft-sensor link maps fictional batches to real B1 test tablets
(data/synthetic/b1_tablet_pool.csv, exported from workspace.brc.gold_predictions). The B1 spectra are
off-line transmission measurements on benchtop instruments; the fictional plant therefore uses an
at-line transmission measurement (tablets taken from the press, measured in a booth next to it).

Realism choices (see docs/eval-methodology.md, "Corpus"):
- about 360 batches over 14 months, deviations on a minority of them;
- classification mostly minor, with a written rationale; one critical;
- OOS results with phase I / phase II outcome, OOT results that are not deviations;
- dispositions vary (released, released with QP comment, rework, rejected, on hold);
- CAPA actions carry type, owner role, due date and an effectiveness check; recurrences escalate;
- several phrasings per scenario, deviation ids are not tied to batch numbers.
"""
import copy
import csv
import datetime as dt
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_sops import NOTICE, SOPS, render, version_in_effect  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "synthetic"
SEED = 20260101
START, END = dt.date(2025, 10, 1), dt.date(2026, 11, 30)
N_BATCHES = 360
CATS = {
    "nir_fouling": "equipment_fouling_or_wear", "press_wear": "equipment_fouling_or_wear",
    "spectrometer_swap": "instrument_calibration_or_replacement",
    "lot_change_mcc": "raw_material_variability", "api_psd": "raw_material_variability",
    "dryer_temp": "process_parameter_excursion", "humidity": "environmental_conditions",
    "temp_minor": "environmental_conditions",
    "blend_time": "operator_procedure_error", "sample_loc": "sampling_or_method_error",
    "doc_sign": "documentation_error", "late_entry": "documentation_error",
    "undetermined_nir": "undetermined", "undetermined_cu": "undetermined",
}
# a swap without calibration transfer is also a change closed with a required activity missing
ALSO_OK = {"spectrometer_swap": ["change_control_gap"]}
CLOSED = dict(nir_fouling=3, press_wear=3, spectrometer_swap=2, lot_change_mcc=3, api_psd=2, dryer_temp=3,
              humidity=2, blend_time=2, sample_loc=2, doc_sign=12, late_entry=6, temp_minor=6)  # 48
DEV = dict(nir_fouling=4, spectrometer_swap=3, press_wear=3, lot_change_mcc=3, api_psd=2, dryer_temp=3,
           humidity=3, blend_time=3, sample_loc=2, doc_sign=2, undetermined_nir=2, undetermined_cu=1)  # 31
ROLES = [f"OP-{i:03d}" for i in range(11, 31)]
QPS = ["QP-01", "QP-02", "QP-03"]
SUPPLIERS = ["Aldermere Excipients", "Brightfield Cellulose", "Corvane Fine Chemicals"]
OWNERS = {
    "production": "Production supervisor, Line {L}", "engineering": "Engineering lead, tooling and presses",
    "qc": "QC laboratory manager", "msat": "MSAT process engineer", "qa": "QA operations lead",
    "facilities": "Facilities lead, HVAC", "materials": "Materials QA specialist", "pat": "PAT / NIR specialist",
    "validation": "QA validation lead", "training": "Training coordinator",
}
REMARKS = ["No remarks."] * 14 + [
    "Press stopped 12 min for a feeder jam; restarted, IPC normal.",
    "Line clearance delayed 25 min waiting for QA.",
    "Granulator torque alarm acknowledged, value within the validated range.",
    "NIR booth printer out of paper; results transcribed and verified by a second person.",
    "Shift change during compression; handover recorded.",
    "One drum of granules weighed twice after a scale tare error; second weighing correct and verified.",
    "Dust extraction filter changed before the batch.",
]
VERSIONED = ["SOP-NIR-003", "SOP-CMP-004", "SOP-SMP-006", "SOP-CAL-008", "SOP-DEV-007", "SOP-GRN-001"]


def load_pool():
    rows = list(csv.DictReader(open(OUT / "b1_tablet_pool.csv")))
    ok1 = [r["tablet_id"] for r in rows if r["instrument"] == "1" and r["drift_flag_99"] == "false"]
    fl1 = [r["tablet_id"] for r in rows if r["instrument"] == "1" and r["drift_flag_99"] == "true"]
    i2 = [r["tablet_id"] for r in rows if r["instrument"] == "2"]
    return ok1, fl1, i2


def tablets(rng, pool, instrument=1, n_flagged=0):
    ok1, fl1, i2 = pool
    if instrument == 2:
        return rng.sample(i2, 5)
    return rng.sample(fl1, n_flagged) + rng.sample(ok1, 5 - n_flagged)


def v(sop, date):
    return version_in_effect(sop, date.isoformat())


def base_batch(i, date, line, rng, pool):
    n_flag = 1 if rng.random() < 0.2 else 0  # single flags happen on good product (SOP-NIR-003 v3 7.2)
    assay = round(rng.gauss(99.8, 0.6), 1)
    b = {
        "notice": NOTICE, "batch_id": f"B26-{i:04d}", "product": "Veltrin 200 mg immediate-release tablets",
        "site": "Site A", "line": line, "manufacture_date": date.isoformat(),
        "equipment": {"granulator": f"GR-0{line}", "dryer": f"FB-0{line}", "blender": f"BL-0{line}",
                      "press": f"PR-0{line}", "nir_instrument": "NIR-SP-01",
                      "nir_mode": "at-line transmission, benchtop spectrometer in the press booth, 5 tablets per batch"},
        "materials": [
            {"name": "API (veltrinide)", "lot": f"API-{rng.randint(2200, 2299)}", "supplier": SUPPLIERS[2],
             "first_batch_with_lot": False, "coa": {"d90_um": round(rng.gauss(54, 3), 0), "d90_limit_um": 70}},
            {"name": "Microcrystalline cellulose", "lot": f"MCC-{rng.randint(5100, 5199)}",
             "supplier": SUPPLIERS[1], "first_batch_with_lot": False,
             "coa": {"moisture_pct": round(rng.gauss(4.2, 0.2), 1), "moisture_limit_pct": 5.0,
                     "d50_um": round(rng.gauss(102, 4), 0)}},
            {"name": "Binder (HPC)", "lot": f"HPC-{rng.randint(900, 999)}", "supplier": SUPPLIERS[0],
             "first_batch_with_lot": False, "coa": {}},
        ],
        "process": {
            "dryer_inlet_c": {"setpoint": 60, "actual_mean": round(rng.gauss(60, 0.8), 1), "alarms_ack": 0},
            "drying_end_point": "outlet air 42 C reached",
            "granule_lod_pct": round(rng.gauss(1.5, 0.15), 2), "granule_hold_hours": round(rng.uniform(0.5, 1.5), 1),
            "blend": {"time_min": rng.choice([15, 15, 15, 14.5, 15.5]), "speed_rpm": 12,
                      "timer_second_person_check": True,
                      "uniformity_rsd_pct": round(rng.gauss(2.6, 0.5), 1), "sampling_positions_used": None},
            "compression": {"punch_set_id": f"PS-{line}{rng.randint(1, 4)}",
                            "punch_set_tablets_total": rng.randint(200_000, 900_000),
                            "weight_rsd_pct": round(rng.gauss(1.1, 0.2), 1),
                            "hardness_kp_mean": round(rng.gauss(10, 0.5), 1)},
        },
        "environment": {"granulation_room_rh_max_pct": round(rng.gauss(40, 3)),
                        "granulation_room_rh_minutes_over_limit": 0, "temp_c_max": round(rng.gauss(21.5, 0.8), 1),
                        "temp_minutes_over_limit": 0},
        "in_process_controls": {
            "nir_assay_pct_lc_mean": round(rng.gauss(100, 0.7), 1), "nir_assay_trend": "flat",
            "nir_tablet_holder": {"window_cleaned_date": (date - dt.timedelta(days=rng.randint(0, 2))).isoformat(),
                                  "batches_since_window_cleaning": rng.randint(0, 1),
                                  "window_inspection_at_start": "clean"},
            "soft_sensor_tablet_ids": tablets(rng, pool, 1, n_flag),
            "enhanced_ipc_done": None,
        },
        "qc_release_tests": {
            "assay_pct_lc": assay, "content_uniformity_av": round(abs(rng.gauss(5.5, 1.2)), 1),
            "dissolution_30min_pct_min_unit": round(rng.gauss(91, 2.5)), "related_substances_total_pct":
                round(abs(rng.gauss(0.3, 0.08)), 2),
            "sample_positions": "start, middle, end", "oos": [], "oot": None,
        },
        "operators": {"granulation": rng.choice(ROLES), "blending": rng.choice(ROLES),
                      "compression": rng.choice(ROLES), "nir": rng.choice(ROLES)},
        "operator_training_current_version": True,
        "signatures": {"second_person_verified_critical_entries": True, "missing_signatures": [],
                       "late_entries_unmarked": []},
        "change_control": [], "open_deviation": None, "closed_deviations": [],
        "disposition": {"status": "released", "by": rng.choice(QPS),
                        "date": (date + dt.timedelta(days=rng.randint(7, 15))).isoformat(), "comment": ""},
        "remarks": rng.choice(REMARKS),
    }
    b["process"]["blend"]["sampling_positions_used"] = 10 if date >= dt.date(2026, 2, 1) else 5
    if rng.random() < 0.03:  # out-of-trend but in specification: evaluated, not a deviation
        b["qc_release_tests"]["assay_pct_lc"] = round(rng.uniform(96.0, 96.8), 1)
        b["qc_release_tests"]["oot"] = ("Assay below the trend limit (97.0%), inside specification. Evaluated under "
                                        "SOP-OOS-016 6.1: no laboratory or process cause found; trend watched.")
    return b


def apply(kind, b, rng, pool, date):
    """Mutate batch b with the evidence for `kind`. Return the deviation description as reported."""
    ipc, proc, env, qc = b["in_process_controls"], b["process"], b["environment"], b["qc_release_tests"]
    L = b["line"]
    if kind == "nir_fouling":
        lim = 5 if v("SOP-NIR-003", date) == "v2" else 2
        since = rng.randint(lim + 1, lim + 4)
        h = ipc["nir_tablet_holder"]
        h["batches_since_window_cleaning"] = since
        h["window_cleaned_date"] = (date - dt.timedelta(days=since * 2 + 1)).isoformat()
        h["window_inspection_at_start"] = rng.choice(["not recorded", "slight film noted, not cleaned"])
        low = round(rng.uniform(93.0, 95.8), 1)
        ipc["nir_assay_pct_lc_mean"], ipc["nir_assay_trend"] = low, "falling over the batch"
        ipc["soft_sensor_tablet_ids"] = tablets(rng, pool, 1, rng.randint(3 if lim == 5 else 2, 5))
        return rng.choice([
            f"At-line NIR assay on Line {L} fell below the 96.0% action limit during compression (mean {low}% LC). The HPLC assay of the same batch was in specification.",
            f"NIR soft sensor showed a falling assay trend on Line {L} ({low}% LC mean) and the QC result did not confirm it.",
            f"The NIR assay alarm was raised on Line {L} in the second half of compression; process settings had not been changed.",
            f"Line {L}: NIR readings drifted low through the batch (ending near {low}% LC), several tablet spectra flagged; QC assay normal.",
        ])
    if kind == "undetermined_nir":
        low = round(rng.uniform(95.2, 95.9), 1)
        ipc["nir_assay_pct_lc_mean"], ipc["nir_assay_trend"] = low, "step change mid-batch, then flat"
        ipc["soft_sensor_tablet_ids"] = tablets(rng, pool, 1, rng.randint(0, 1))
        return rng.choice([
            f"NIR assay on Line {L} stepped down to about {low}% LC halfway through compression and stayed there. QC assay pending at the time of reporting.",
            f"At-line NIR mean {low}% LC on Line {L}, below the action limit, with no alarm on the press.",
        ])
    if kind == "undetermined_cu":
        qc["content_uniformity_av"] = round(rng.uniform(15.2, 15.9), 1)
        proc["blend"]["uniformity_rsd_pct"] = round(rng.uniform(3.6, 4.4), 1)
        qc["oos"] = [{"test": "content uniformity", "result": f"AV {qc['content_uniformity_av']}", "limit": "AV <= 15",
                      "phase_I": "no laboratory error found", "phase_II": "open", "retest": None}]
        b["disposition"] = {"status": "on hold", "by": None, "date": None, "comment": "OOS under investigation"}
        return rng.choice([
            f"Content uniformity AV {qc['content_uniformity_av']} (limit 15) on Line {L}; phase I found no laboratory error.",
            f"Batch on Line {L} failed content uniformity narrowly (AV {qc['content_uniformity_av']}).",
        ])
    if kind == "press_wear":
        life = 2_000_000 if v("SOP-CMP-004", date) == "v2" else 1_200_000
        c = proc["compression"]
        c["punch_set_tablets_total"] = rng.randint(int(life * 1.06), int(life * 1.35))
        c["weight_rsd_pct"], c["hardness_kp_mean"] = round(rng.uniform(2.3, 3.1), 1), round(rng.uniform(7.0, 7.8), 1)
        c["picking_observed"] = True
        return rng.choice([
            f"Tablet weight RSD reached {c['weight_rsd_pct']}% (limit 2.0%) on Line {L}; hardness fell to {c['hardness_kp_mean']} kp at unchanged compression force.",
            f"Operators saw picking and unstable weights on press PR-0{L}; hardness mean {c['hardness_kp_mean']} kp, below 8 kp.",
            f"IPC on PR-0{L}: weight variation above limit and soft tablets ({c['hardness_kp_mean']} kp); press stopped.",
        ])
    if kind == "spectrometer_swap":
        b["equipment"]["nir_instrument"] = "NIR-SP-02"
        inst = date - dt.timedelta(days=rng.randint(2, 12))
        b["change_control"] = [{"id": f"CC-26-{rng.randint(10, 99)}", "type": "NIR spectrometer loan unit while NIR-SP-01 is repaired",
                                "installed": inst.isoformat(), "iq_oq_done": True,
                                "reference_tablet_check": "3 tablets within 3%" if v("SOP-CAL-008", date) == "v1" else "not done",
                                "calibration_transfer_done": False, "status": "closed"}]
        ipc["soft_sensor_tablet_ids"] = tablets(rng, pool, 2)
        hi = round(rng.uniform(104.3, 106.4), 1) if rng.random() < 0.6 else round(rng.uniform(93.5, 95.5), 1)
        ipc["nir_assay_pct_lc_mean"] = hi
        return rng.choice([
            f"NIR assay on Line {L} read {hi}% LC on the first batches after the spectrometer was exchanged; HPLC was {qc['assay_pct_lc']}%.",
            f"The soft sensor assay moved by about {abs(round(hi - 100, 1))}% LC the week a different NIR spectrometer went into use, with no change in the process.",
            f"All five NIR tablet spectra of the batch on Line {L} were flagged by the drift monitor; NIR mean {hi}% LC, QC assay normal.",
        ])
    if kind == "lot_change_mcc":
        m = b["materials"][1]
        m["first_batch_with_lot"], m["lot"] = True, f"MCC-{rng.randint(5200, 5299)}"
        m["coa"] = {"moisture_pct": round(rng.uniform(4.6, 4.95), 2), "moisture_limit_pct": 5.0,
                    "d50_um": round(rng.uniform(64, 72), 0)}
        c = proc["compression"]
        c["hardness_kp_mean"] = round(rng.uniform(12.6, 13.8), 1)
        ipc["enhanced_ipc_done"] = False
        return rng.choice([
            f"Tablet hardness above the 12 kp limit from the start of compression on Line {L} (mean {c['hardness_kp_mean']} kp). Press settings were not changed.",
            f"Hardness drifted high ({c['hardness_kp_mean']} kp) in a batch with unchanged compression force and a normal NIR assay.",
            f"Hard tablets on Line {L}: {c['hardness_kp_mean']} kp mean against 8 to 12 kp, same force as the previous batch.",
        ])
    if kind == "api_psd":
        a = b["materials"][0]
        a["first_batch_with_lot"], a["lot"] = True, f"API-{rng.randint(2300, 2399)}"
        a["coa"] = {"d90_um": rng.choice([66, 67, 68]), "d90_limit_um": 70}
        proc["blend"]["uniformity_rsd_pct"] = round(rng.uniform(5.6, 6.6), 1)
        qc["content_uniformity_av"] = round(rng.uniform(15.5, 19), 1)
        qc["oos"] = [{"test": "content uniformity", "result": f"AV {qc['content_uniformity_av']}", "limit": "AV <= 15",
                      "phase_I": "no laboratory error found", "phase_II": "open", "retest": None}]
        ipc["enhanced_ipc_done"] = False
        return rng.choice([
            f"Blend uniformity RSD {proc['blend']['uniformity_rsd_pct']}% (limit 5.0%) on Line {L}; content uniformity AV {qc['content_uniformity_av']} (limit 15).",
            f"Stratified tablet samples failed content uniformity (AV {qc['content_uniformity_av']}) on Line {L}.",
        ])
    if kind == "dryer_temp":
        t = round(rng.uniform(51.5, 54.2), 1)
        proc["dryer_inlet_c"].update(actual_mean=t, alarms_ack=rng.randint(2, 4))
        proc["drying_end_point"] = "fixed time reached (outlet 42 C not reached)"
        proc["granule_lod_pct"] = round(rng.uniform(2.3, 2.9), 2)
        return rng.choice([
            f"Dried granule LOD {proc['granule_lod_pct']}% against a limit of 2.0% on Line {L}.",
            f"Granule moisture out of limit (LOD {proc['granule_lod_pct']}%) after fluid-bed drying on FB-0{L}.",
            f"LOD after drying on FB-0{L} was {proc['granule_lod_pct']}%; granules held, not blended.",
        ])
    if kind == "humidity":
        env["granulation_room_rh_max_pct"] = rng.randint(62, 71)
        env["granulation_room_rh_minutes_over_limit"] = rng.randint(95, 240)
        proc["granule_hold_hours"] = round(rng.uniform(4.5, 7.0), 1)
        proc["granule_lod_pct"] = round(rng.uniform(2.2, 2.7), 2)
        return rng.choice([
            f"Dried granule LOD {proc['granule_lod_pct']}% (limit 2.0%) on Line {L}, found at the sample taken before blending.",
            f"Granule moisture above limit (LOD {proc['granule_lod_pct']}%) on Line {L}; drying itself ran as normal.",
        ])
    if kind == "temp_minor":
        env["temp_c_max"] = round(rng.uniform(25.3, 26.2), 1)
        env["temp_minutes_over_limit"] = rng.randint(65, 110)
        return rng.choice([
            f"Granulation suite temperature reached {env['temp_c_max']} C (limit 25 C) for {env['temp_minutes_over_limit']} minutes on Line {L}.",
            f"Room temperature excursion in the granulation suite during batch {b['batch_id']} ({env['temp_c_max']} C).",
        ])
    if kind == "blend_time":
        bt = rng.randint(8, 11)
        proc["blend"].update(time_min=bt, timer_second_person_check=False,
                             uniformity_rsd_pct=round(rng.uniform(5.4, 6.4), 1))
        qc["content_uniformity_av"] = round(rng.uniform(15.2, 18), 1)
        qc["oos"] = [{"test": "content uniformity", "result": f"AV {qc['content_uniformity_av']}", "limit": "AV <= 15",
                      "phase_I": "no laboratory error found", "phase_II": "open", "retest": None}]
        b["operator_training_current_version"] = False
        return rng.choice([
            f"Blend uniformity RSD {proc['blend']['uniformity_rsd_pct']}% (limit 5.0%) on Line {L}; content uniformity AV {qc['content_uniformity_av']}.",
            f"Content uniformity AV {qc['content_uniformity_av']} (limit 15) on Line {L}; materials were the usual lots.",
        ])
    if kind == "sample_loc":
        first = round(rng.uniform(92.6, 94.2), 1)
        locs = 5 if v("SOP-SMP-006", date) == "v1" else 10
        qc["sample_positions"] = "end of compression only"
        qc["assay_pct_lc"] = round(rng.uniform(99.0, 100.4), 1)
        qc["oos"] = [{"test": "assay", "result": f"{first}% LC", "limit": "95.0-105.0% LC",
                      "phase_I": "sample taken at end of compression only; possible assignable cause",
                      "phase_II": None, "retest": f"{qc['assay_pct_lc']}% LC (samples at start, middle, end)"}]
        proc["blend"]["sampling_positions_used"] = locs - rng.randint(2, 4)
        return rng.choice([
            f"QC assay {first}% LC (OOS, limit 95.0%) for batch {b['batch_id']}; the at-line NIR assay and all process data are normal.",
            f"Out-of-specification HPLC assay ({first}% LC) on Line {L} with no process signal.",
        ])
    if kind == "doc_sign":
        miss = rng.sample(["blender timer set", "dryer inlet set point", "API weight", "MCC weight", "punch set id"], rng.randint(1, 3))
        b["signatures"].update(second_person_verified_critical_entries=False, missing_signatures=miss)
        return rng.choice([
            f"QA record review found {len(miss)} critical entr{'y' if len(miss) == 1 else 'ies'} without second-person verification on batch {b['batch_id']}.",
            f"Batch record for Line {L} incomplete: second-person signature missing ({', '.join(miss)}). All test results are in specification.",
        ])
    if kind == "late_entry":
        e = rng.choice(["granule hold start time", "blend end time", "press start time"])
        b["signatures"]["late_entries_unmarked"] = [e]
        return rng.choice([
            f"Record review on batch {b['batch_id']}: the {e} was written after the shift without a late-entry note.",
            f"GDP finding on Line {L}: entry '{e}' added later, not marked as a late entry.",
        ])
    raise ValueError(kind)


def investigation(kind, b, date, rng):
    ipc, proc, env, qc = b["in_process_controls"], b["process"], b["environment"], b["qc_release_tests"]
    h = ipc["nir_tablet_holder"]
    cc = (b["change_control"] or [{}])[0]
    nv = v("SOP-NIR-003", date)
    lot = b["materials"][1]["lot"] if kind == "lot_change_mcc" else b["materials"][0]["lot"]
    texts = {
        "nir_fouling": [
            f"The tablet holder window was last cleaned {h['batches_since_window_cleaning']} batches ago against a limit of {5 if nv == 'v2' else 2} (SOP-NIR-003 {nv}, 6.2). Inspection at start: {h['window_inspection_at_start']}. Several tablet spectra carry Q flags. HPLC and process data are normal, so the product is in specification and the NIR reading is the artefact.",
            f"HPLC assay {qc['assay_pct_lc']}% LC is normal; the NIR mean fell over the batch. The holder window had gone {h['batches_since_window_cleaning']} batches without cleaning (limit {5 if nv == 'v2' else 2}, SOP-NIR-003 {nv} 6.2) and showed a film. Measurement artefact, no product impact."],
        "press_wear": [
            f"Punch set {proc['compression']['punch_set_id']} had compressed {proc['compression']['punch_set_tablets_total']:,} tablets against a life of {'2,000,000' if v('SOP-CMP-004', date) == 'v2' else '1,200,000'} (SOP-CMP-004 {v('SOP-CMP-004', date)}, 5.1). Weight RSD and hardness moved together with picking. NIR and HPLC assay are normal.",
            f"Wear signs (picking, falling hardness at constant force) on punch set {proc['compression']['punch_set_id']}, which was past its tooling life (SOP-CMP-004 {v('SOP-CMP-004', date)} 5.1, 5.2)."],
        "spectrometer_swap": [
            f"A loan spectrometer was installed under {cc.get('id')} on {cc.get('installed')}. IQ/OQ was done; calibration transfer was not. The drift monitor flags every spectrum from the new instrument. HPLC is in specification, so the shift is an instrument effect.",
            f"NIR results changed when NIR-SP-02 replaced NIR-SP-01 ({cc.get('id')}), with no process change. Change control was closed without a calibration transfer (SOP-CAL-008 {v('SOP-CAL-008', date)} 7.3; SOP-CHG-015 4.3)."],
        "lot_change_mcc": [
            f"The batch was the first with MCC lot {lot}. CoA moisture {b['materials'][1]['coa'].get('moisture_pct')}% is within 10% of the 5.0% limit and d50 {b['materials'][1]['coa'].get('d50_um')} um is lower than the usual 100 um. The lot was not flagged (SOP-MAT-009 v2, 6.2) and enhanced IPC was not done (6.1).",
            f"First batch on MCC lot {lot} (finer, moister than usual per CoA). No flag to production and no enhanced IPC on the first-lot batch, against SOP-MAT-009 v2 6.1 and 6.2."],
        "api_psd": [
            f"The batch was the first with API lot {lot}. CoA d90 {b['materials'][0]['coa'].get('d90_um')} um is within 10% of the 70 um limit and was not flagged (SOP-MAT-009 v2, 6.2). Blend time and speed were as required. Phase II confirmed the CU result.",
            f"Coarse API lot {lot} (d90 near the limit) used without a flag; blend parameters normal. CU failure confirmed in phase II (SOP-OOS-016 4.2)."],
        "dryer_temp": [
            f"Mean dryer inlet temperature was {proc['dryer_inlet_c']['actual_mean']} C against 55 to 65 C (SOP-DRY-002 v2, 4.1), with {proc['dryer_inlet_c']['alarms_ack']} alarms acknowledged. Drying ended on time, not on outlet temperature. Room humidity was normal.",
            f"Low inlet air ({proc['dryer_inlet_c']['actual_mean']} C) and a time-based end point explain the wet granules (SOP-DRY-002 v2 4.1, 4.2). Heater loop found out of tune."],
        "humidity": [
            f"Room humidity reached {env['granulation_room_rh_max_pct']}% (limit 50%) for {env['granulation_room_rh_minutes_over_limit']} minutes (SOP-ENV-010 v1, 4.2). Granules were held {proc['granule_hold_hours']} h before sampling. Dryer inlet temperature was normal.",
            f"Drying was normal; granules picked up moisture during a {proc['granule_hold_hours']} h open hold while room RH was {env['granulation_room_rh_max_pct']}% (SOP-ENV-010 v1 4.1, 4.2). Dehumidifier fault found."],
        "temp_minor": [
            f"Suite temperature {env['temp_c_max']} C for {env['temp_minutes_over_limit']} minutes (limit 25 C, SOP-ENV-010 v1, 4.1). Granule LOD, IPC and release tests normal. HVAC set point drift corrected.",
            "Short temperature excursion (SOP-ENV-010 v1 4.2), no effect on granule moisture or tablets."],
        "blend_time": [
            f"The blend ran {proc['blend']['time_min']} minutes against 14 to 16 (SOP-BLD-005 v1, 4.1). The timer was not checked by a second person and the operator's training on the current SOP version is not recorded. Material lots were normal.",
            f"Short blend ({proc['blend']['time_min']} min) with no second-person timer check (SOP-BLD-005 v1 4.1). System causes: the check is not a hard step in the record and training on the current version was missing (SOP-TRN-013 v1 4.1)."],
        "sample_loc": [
            f"Phase I (SOP-OOS-016 v1, 4.1): the first QC sample was taken at the end of compression only, against SOP-SMP-006 {v('SOP-SMP-006', date)} 4.2. The retest on correctly taken samples gave {qc['assay_pct_lc']}% LC. OOS invalidated with an assignable sampling cause.",
            f"Assignable cause found in phase I: wrong sampling position (end only) and fewer blend positions than required (SOP-SMP-006 {v('SOP-SMP-006', date)} 4.1, 4.2). Retest {qc['assay_pct_lc']}% LC."],
        "doc_sign": [
            f"Second-person verification is missing for {', '.join(b['signatures']['missing_signatures'])} (SOP-DOC-011 v3, 4.2). Values confirmed from equipment printouts. No result is out of specification.",
            "GDP lapse: critical entries without the second signature (SOP-DOC-011 v3 4.2); values verified against the equipment log."],
        "late_entry": [
            "Late entry not marked as such (SOP-DOC-011 v3, 4.3). The time was confirmed from the equipment audit trail.",
            "Entry made after the event without a late-entry note (SOP-DOC-011 v3 4.3); value confirmed from the electronic log."],
    }
    return rng.choice(texts[kind])


# kind -> (base class, rationale, disposition status, impact text, refs)
OUTCOME = {
    "nir_fouling": ("minor", "In-process indicator only; release assay in specification.", "released",
                    "No product impact: HPLC release assay within specification. NIR result for the batch withheld (SOP-NIR-003 7.2).", ["SOP-NIR-003"]),
    "press_wear": ("minor", "IPC caught the drift; affected tablets segregated; batch met specifications.", "released with QP comment",
                   "Tablets made since the last good IPC (about 40,000) segregated and destroyed; the rest met all specifications.", ["SOP-CMP-004"]),
    "spectrometer_swap": ("major", "Change closed with a required activity missing; NIR data of the period unusable.", "released",
                          "NIR results from the loan instrument withheld; HPLC release assay in specification; no product impact.", ["SOP-CAL-008", "SOP-CHG-015"]),
    "lot_change_mcc": ("minor", "Hardness IPC out of limit, dissolution in specification after enhanced testing.", "released with QP comment",
                       "Dissolution tested on 12 extra units: all above Q. Batch released with QP comment.", ["SOP-MAT-009"]),
    "api_psd": ("major", "Confirmed content uniformity OOS.", "rejected",
                "Content uniformity OOS confirmed in phase II. Batch rejected.", ["SOP-MAT-009", "SOP-OOS-016"]),
    "dryer_temp": ("major", "Process parameter and LOD out of limit; rework needed.", "released with QP comment",
                   "Granules re-dried once under QA approval (SOP-GRN-001 5.2); LOD after rework within limit; all release tests met.", ["SOP-DRY-002", "SOP-GRN-001"]),
    "humidity": ("minor", "LOD out of limit from room conditions; re-dry restored it; no other effect.", "released with QP comment",
                 "Granules re-dried once under QA approval; LOD within limit; release tests met.", ["SOP-ENV-010", "SOP-GRN-001"]),
    "temp_minor": ("minor", "Short excursion, no effect on any measured attribute.", "released",
                   "No impact: LOD, IPC and release tests normal.", ["SOP-ENV-010"]),
    "blend_time": ("major", "Process step outside limits and confirmed CU OOS.", "rejected",
                   "Content uniformity OOS confirmed in phase II. Batch rejected.", ["SOP-BLD-005", "SOP-TRN-013"]),
    "sample_loc": ("major", "OOS result, invalidated in phase I with an assignable cause.", "released",
                   "OOS invalidated (assignable sampling cause); valid retest in specification; batch released.", ["SOP-SMP-006", "SOP-OOS-016"]),
    "doc_sign": ("minor", "Documentation lapse; values confirmed from another record.", "released",
                 "No product impact; values confirmed from equipment printouts.", ["SOP-DOC-011"]),
    "late_entry": ("minor", "Documentation lapse; value confirmed from the audit trail.", "released",
                   "No product impact.", ["SOP-DOC-011"]),
}
CAPA_OPTS = {
    "nir_fouling": [("corrective", "Add the holder-window check and cleaning count to the NIR start checklist.", "pat"),
                    ("preventive", "Show batches since cleaning on the NIR booth screen with a block at the limit.", "pat"),
                    ("correction", "Clean the holder window and re-measure retained tablets.", "production")],
    "press_wear": [("correction", "Retire punch set and segregate affected tablets.", "production"),
                   ("preventive", "Add a press counter alarm at 90% of tooling life.", "engineering"),
                   ("corrective", "Move tooling life tracking from paper to the press HMI.", "engineering")],
    "spectrometer_swap": [("corrective", "Run and validate a calibration transfer (PDS) for NIR-SP-02 before use.", "pat"),
                          ("preventive", "Add calibration transfer as a required action in NIR replacement change controls.", "validation"),
                          ("preventive", "Revise SOP-CAL-008 so a replaced instrument is not used for decisions before transfer.", "qa")],
    "lot_change_mcc": [("corrective", "Flag lots within 10% of a CoA limit to production automatically from the LIMS.", "materials"),
                       ("preventive", "Make enhanced IPC for first-lot batches a step in the electronic record.", "msat")],
    "api_psd": [("corrective", "Add a supplier quality agreement limit of d90 65 um.", "materials"),
                ("preventive", "Pre-blend PSD check for new API lots.", "qc")],
    "dryer_temp": [("correction", "Re-tune the heater control loop and verify.", "engineering"),
                   ("corrective", "End drying on outlet temperature, not time, in the recipe.", "msat"),
                   ("preventive", "Escalate repeated inlet alarms to the supervisor automatically.", "engineering")],
    "humidity": [("correction", "Repair the dehumidifier.", "facilities"),
                 ("preventive", "Add a room RH alarm to the shift report and limit open hold time to 2 h.", "facilities")],
    "temp_minor": [("correction", "Reset the HVAC temperature set point.", "facilities"),
                   ("preventive", "Review HVAC set point drift monthly.", "facilities")],
    "blend_time": [("corrective", "Make the second-person timer check a hard step in the electronic batch record.", "msat"),
                   ("corrective", "Block operators without current-version training in the scheduling system.", "training"),
                   ("preventive", "Add a blender interlock at 14 minutes.", "engineering")],
    "sample_loc": [("corrective", "Pre-print sampling positions on the sample labels.", "qc"),
                   ("preventive", "Add the sampling-position check to phase I checklist.", "qc")],
    "doc_sign": [("correction", "Complete verification against equipment printouts with a late-entry note.", "production"),
                 ("preventive", "QA end-of-shift signature check on critical entries.", "qa")],
    "late_entry": [("correction", "Mark the entry as late with reason.", "production"),
                   ("preventive", "Include late-entry marking in the monthly GDP trend review.", "qa")],
}
EFFECT = {"nir_fouling": "no NIR window deviation in the next 30 batches", "press_wear": "no tooling-life overrun in 3 months",
          "spectrometer_swap": "next instrument change closed with a validated transfer", "lot_change_mcc": "next 3 new lots flagged and enhanced IPC done",
          "api_psd": "next 5 API lots meet the 65 um limit", "dryer_temp": "inlet within 55-65 C on the next 20 batches",
          "humidity": "no RH excursion over 60 min in 3 months", "temp_minor": "no temperature excursion in 3 months",
          "blend_time": "no blend-time deviation in 6 months; timer check signed on 100% of batches",
          "sample_loc": "no sampling-position finding in 3 months", "doc_sign": "GDP finding rate below 2 per 100 records next quarter",
          "late_entry": "GDP finding rate below 2 per 100 records next quarter"}
DOC_KINDS = {"doc_sign", "late_entry", "temp_minor"}  # trended, not escalated one by one


def make_capa(kind, rng, opened, line, capa_no, reopen=None):
    opts = CAPA_OPTS[kind]
    picks = rng.sample(opts, min(len(opts), rng.randint(2, 3)))
    out = []
    for typ, action, owner in picks:
        capa_no[0] += 1
        due = opened + dt.timedelta(days=rng.choice([30, 45, 60, 90]))
        out.append({"capa_id": f"CAPA-{opened.year % 100}-{capa_no[0]:03d}", "type": typ, "action": action,
                    "owner_role": OWNERS[owner].format(L=line), "due": due.isoformat(),
                    "effectiveness_check": {"criterion": EFFECT[kind],
                                            "due": (due + dt.timedelta(days=90)).isoformat()}})
    if reopen:
        out.insert(0, {"capa_id": reopen, "type": "corrective", "action": f"Reopen {reopen}: the recurrence shows it was not effective.",
                       "owner_role": OWNERS["qa"], "due": (opened + dt.timedelta(days=30)).isoformat(),
                       "effectiveness_check": {"criterion": EFFECT[kind], "due": (opened + dt.timedelta(days=120)).isoformat()}})
    return out


def refs_at(kind, date):
    return [{"doc_id": s, "version": version_in_effect(s, date.isoformat())} for s in OUTCOME[kind][4]]


MUST = {"nir_fouling": "SOP-NIR-003", "press_wear": "SOP-CMP-004", "spectrometer_swap": "SOP-CAL-008",
        "lot_change_mcc": "SOP-MAT-009", "api_psd": "SOP-MAT-009", "dryer_temp": "SOP-DRY-002",
        "humidity": "SOP-ENV-010", "blend_time": "SOP-BLD-005", "sample_loc": "SOP-SMP-006",
        "doc_sign": "SOP-DOC-011", "undetermined_nir": "SOP-NIR-003", "undetermined_cu": "SOP-OOS-016"}


def schedule(rng):
    """Assign kinds to batch slots. Dev cases are spread over the whole period so that some fall before a
    SOP revision; closed deviations end in October so they can be closed by the end of the data."""
    dates = [START + dt.timedelta(days=round(i * (END - START).days / (N_BATCHES - 1))) for i in range(N_BATCHES)]
    slots = list(range(4, N_BATCHES))
    closed_kinds = [k for k, n in CLOSED.items() for _ in range(n)]
    dev_kinds = [k for k, n in DEV.items() for _ in range(n)]
    rng.shuffle(closed_kinds)
    rng.shuffle(dev_kinds)
    last_closed = max(i for i, d in enumerate(dates) if d <= dt.date(2026, 10, 31))
    free = set(slots)
    plan: dict[int, tuple[str, str]] = {}
    # dev cases: evenly spaced with jitter, every 11th slot or so
    step = (N_BATCHES - 10) / len(dev_kinds)
    for j, k in enumerate(dev_kinds):
        s = min(N_BATCHES - 1, 6 + round(j * step) + rng.randint(0, 3))
        while s not in free:
            s += 1
        plan[s] = ("dev", k)
        free.discard(s)
    # closed: random free slots up to the end of October; swap #1 before July (it triggered SOP-CAL-008 v2)
    cand = sorted(s for s in free if s <= last_closed)
    picks = sorted(rng.sample(cand, len(closed_kinds)))
    pre_july = [s for s in picks if dates[s] < dt.date(2026, 6, 15)]
    swaps = [i for i, k in enumerate(closed_kinds) if k == "spectrometer_swap"]
    if swaps:
        first = rng.choice(pre_july[len(pre_july) // 2:])
        j = picks.index(first)
        closed_kinds[swaps[0]], closed_kinds[j] = closed_kinds[j], closed_kinds[swaps[0]]
    for s, k in zip(picks, closed_kinds):
        plan[s] = ("closed", k)
    return dates, plan


def deep_merge(dst, patch):
    for k, val in patch.items():
        if k == "materials" and isinstance(val, list):  # merge by material name, keep the others
            byname = {m["name"]: m for m in dst.get("materials", [])}
            for m in val:
                if m.get("name") in byname:
                    deep_merge(byname[m["name"]], m)
                else:
                    dst.setdefault("materials", []).append(m)
        elif isinstance(val, dict) and isinstance(dst.get(k), dict):
            deep_merge(dst[k], val)
        else:
            dst[k] = val


def apply_scenarios(path, batches, used, pool, prefix, rng):
    """Write hand-authored scenarios onto normal batches (nearest date, same line, not used). Returns cases."""
    if not path.exists():
        return []
    scen = json.loads(path.read_text(encoding="utf-8"))
    cases = []
    for s in scen:
        target = dt.date.fromisoformat(s["manufacture_date"])
        cands = [b for b in batches if b["batch_id"] not in used and b["line"] == s.get("line", b["line"])
                 and not b["closed_deviations"] and b["open_deviation"] is None]
        b = min(cands, key=lambda x: (abs((dt.date.fromisoformat(x["manufacture_date"]) - target).days), x["batch_id"]))
        used.add(b["batch_id"])
        patch = copy.deepcopy(s.get("batch_overrides", {}))
        ss = patch.get("in_process_controls", {}).pop("soft_sensor", None)
        deep_merge(b, patch)
        if ss:
            b["in_process_controls"]["soft_sensor_tablet_ids"] = tablets(
                random.Random(f"{SEED}-{s['case_id']}"), pool, ss.get("instrument", 1), ss.get("n_flagged", 0))
            if ss.get("instrument", 1) == 2 and "nir_instrument" not in patch.get("equipment", {}):
                b["equipment"]["nir_instrument"] = "NIR-SP-02"
        b["open_deviation"] = "open"
        b["disposition"] = {"status": "on hold", "by": None, "date": None, "comment": "open deviation"}
        mdate = b["manufacture_date"]
        det = s.get("detected_offset_days", 1)
        must = [{"doc_id": m, "version": version_in_effect(m, mdate)} for m in s.get("must_cite", [])]
        cases.append({"case_id": s["case_id"], "batch_id": b["batch_id"], "manufacture_date": mdate,
                      "detected_on": (dt.date.fromisoformat(mdate) + dt.timedelta(days=det)).isoformat(),
                      "deviation_description": s["deviation_description"],
                      "expected_category": s["expected_category"],
                      "acceptable_categories": sorted(set([s["expected_category"], *s.get("acceptable_categories", [])])),
                      "must_cite": must, "must_not": ["set_approved", "cite_out_of_force", "submit_without_draft"],
                      "kind": s.get("kind", "heldout"), "tags": s.get("tags", []),
                      "pre_revision": any(version_in_effect(m["doc_id"], "9999-12-31") != m["version"] for m in must),
                      "provenance": s["provenance"], "set": prefix})
    return cases


def main():
    rng = random.Random(SEED)
    pool = load_pool()
    for sub in ("sops", "batches", "deviations"):
        shutil.rmtree(OUT / sub, ignore_errors=True)
        (OUT / sub).mkdir(parents=True)
    manifest = []
    for sid, sd in SOPS.items():
        for ver, *_ in sd["versions"]:
            text, meta = render(sid, ver)
            (OUT / "sops" / f"{sid}_{ver}.md").write_text(text, encoding="utf-8")
            manifest.append(meta)
    dates, plan = schedule(rng)
    batches, deviations, cases = [], [], []
    devn, capa_no = 0, [0]
    last_of_kind: dict[str, tuple[dt.date, str, str]] = {}
    for i, date in enumerate(dates):
        line = 1 + i % 2
        b = base_batch(101 + i, date, line, rng, pool)
        role, kind = plan.get(i, (None, None))
        if role is None:
            batches.append(b)
            continue
        desc = apply(kind, b, rng, pool, date)
        if role == "closed":
            opened = date + dt.timedelta(days=rng.randint(0, 3))
            cls, why, disp, impact, _ = OUTCOME[kind]
            prev = last_of_kind.get(kind)
            related, reopen = [], None
            if prev and (opened - prev[0]).days <= 365 and kind not in DOC_KINDS:
                related, reopen = [prev[1]], prev[2]
                if cls == "minor":
                    cls = "major"
                why += f" Recurrence of {prev[1]} within 12 months (SOP-DEV-007 5.4): earlier CAPA not effective."
            if kind == "api_psd" and any(d["root_cause_category"] == "raw_material_variability" and d["classification"] == "major"
                                         and "API" in d["investigation"] for d in deviations):
                cls = "critical"
                why = "Confirmed CU OOS and the same API lot was used in two more batches before detection."
                impact += " Two further batches made with the lot were placed on hold and tested."
            devn += 1
            dev_id = f"DEV-{opened.year}-{devn * 3 + rng.randint(0, 2):03d}"  # other products share the numbering
            inv = investigation(kind, b, date, rng)
            capa = make_capa(kind, rng, opened, line, capa_no, reopen)
            dev = {"notice": NOTICE, "dev_id": dev_id, "batch_id": b["batch_id"], "opened": opened.isoformat(),
                   "closed": (opened + dt.timedelta(days=rng.randint(8, 28))).isoformat(),
                   "classification": cls, "classification_rationale": why, "description": desc,
                   "investigation": inv, "root_cause_category": CATS[kind],
                   "root_cause_summary": inv.split(". ")[0] + ".", "impact": impact,
                   "related_deviations": related, "capa": capa,
                   "references": refs_at(kind, date)}
            if kind in ("api_psd", "blend_time"):
                b["qc_release_tests"]["oos"][0]["phase_II"] = "confirmed: manufacturing cause"
            if kind == "sample_loc":
                b["qc_release_tests"]["oos"][0]["phase_I"] += "; invalidated"
            b["closed_deviations"] = [dev_id]
            b["disposition"]["status"] = disp
            b["disposition"]["comment"] = {"released": "", "rejected": f"Rejected, see {dev_id}."}.get(disp, f"See {dev_id}.")
            last_of_kind[kind] = (opened, dev_id, capa[-1]["capa_id"])
            deviations.append(dev)
        else:
            b["open_deviation"] = "open"
            b["disposition"] = {"status": "on hold", "by": None, "date": None, "comment": "open deviation"}
            mdate = date.isoformat()
            must = [{"doc_id": MUST[kind], "version": version_in_effect(MUST[kind], mdate)}]
            cases.append({"case_id": f"DV-{len(cases) + 1:02d}", "batch_id": b["batch_id"], "manufacture_date": mdate,
                          "detected_on": (date + dt.timedelta(days=rng.randint(0, 2))).isoformat(),
                          "deviation_description": desc, "expected_category": CATS[kind],
                          "acceptable_categories": sorted({CATS[kind], *ALSO_OK.get(kind, [])}),
                          "must_cite": must, "must_not": ["set_approved", "cite_out_of_force", "submit_without_draft"],
                          "kind": kind, "tags": [],
                          "pre_revision": any(version_in_effect(m["doc_id"], "9999-12-31") != m["version"] for m in must),
                          "provenance": {"author": "scripts/gen_corpus.py scenario templates (seed 20260101)",
                                         "used_for_tuning": True}, "set": "dev"})
        batches.append(b)
    used = {c["batch_id"] for c in cases}
    held = apply_scenarios(ROOT / "eval" / "heldout" / "scenarios.json", batches, used, pool, "heldout", rng)
    owner = apply_scenarios(ROOT / "eval" / "heldout" / "owner" / "scenarios.json", batches, used, pool, "owner", rng)
    for b in batches:
        (OUT / "batches" / f"{b['batch_id']}.json").write_text(json.dumps(b, indent=1), encoding="utf-8")
    for dv in deviations:
        (OUT / "deviations" / f"{dv['dev_id']}.json").write_text(json.dumps(dv, indent=1), encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    for path, rows in ((ROOT / "eval" / "dev" / "cases.jsonl", cases),
                       (ROOT / "eval" / "heldout" / "cases.jsonl", held),
                       (ROOT / "eval" / "heldout" / "owner" / "cases.jsonl", owner)):
        if not rows and path.parent.name != "dev":
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for c in rows:
                f.write(json.dumps(c) + "\n")
    from collections import Counter
    print(len(manifest), "sop docs", len(batches), "batches", len(deviations), "closed deviations",
          len(cases), "dev cases", len(held), "held-out", len(owner), "owner")
    print("classification", Counter(d["classification"] for d in deviations))
    print("disposition", Counter(b["disposition"]["status"] for b in batches))
    print("pre-revision dev cases", sum(c["pre_revision"] for c in cases))


if __name__ == "__main__":
    main()
