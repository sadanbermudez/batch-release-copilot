"""Deterministic generator for the synthetic corpus (seeded). Run: python scripts/gen_corpus.py

Writes data/synthetic/{sops,batches,deviations}/ and eval/cases/cases.jsonl.
All content is fictional. The soft-sensor link maps fictional batches to real B1 test tablets
(data/synthetic/b1_tablet_pool.csv, exported from workspace.brc.gold_predictions).
"""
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
CATS = {
    "nir_fouling": "equipment_fouling_or_wear", "press_wear": "equipment_fouling_or_wear",
    "spectrometer_swap": "instrument_calibration_or_replacement",
    "lot_change_mcc": "raw_material_variability", "api_psd": "raw_material_variability",
    "dryer_temp": "process_parameter_excursion", "humidity": "environmental_conditions",
    "blend_time": "operator_procedure_error", "sample_loc": "sampling_or_method_error",
    "doc_sign": "documentation_error",
}
CLOSED = dict(nir_fouling=4, spectrometer_swap=2, press_wear=2, lot_change_mcc=3, api_psd=2,
              dryer_temp=3, humidity=2, blend_time=2, sample_loc=2, doc_sign=3)  # 25
EVAL = dict(nir_fouling=5, spectrometer_swap=3, press_wear=3, lot_change_mcc=3, api_psd=2,
            dryer_temp=4, humidity=3, blend_time=3, sample_loc=2, doc_sign=2)  # 30
ROLES = [f"OP-{i:03d}" for i in range(11, 31)]
SUPPLIERS = ["Aldermere Excipients", "Brightfield Cellulose", "Corvane Fine Chemicals"]


def load_pool():
    rows = list(csv.DictReader(open(OUT / "b1_tablet_pool.csv")))
    ok1 = [r["tablet_id"] for r in rows if r["instrument"] == "1" and r["drift_flag_99"] == "false"]
    fl1 = [r["tablet_id"] for r in rows if r["instrument"] == "1" and r["drift_flag_99"] == "true"]
    i2 = [r["tablet_id"] for r in rows if r["instrument"] == "2"]
    return ok1, fl1, i2


def d(s):
    return dt.date.fromisoformat(s)


def base_batch(i, date, line, rng, pool):
    ok1, fl1, i2 = pool
    n_clean = rng.randint(0, 1)
    return {
        "notice": NOTICE, "batch_id": f"B26-{i:04d}", "product": "Veltrin 200 mg immediate-release tablets",
        "site": "Site A", "line": line, "manufacture_date": date.isoformat(),
        "equipment": {"granulator": f"GR-0{line}", "dryer": f"FB-0{line}", "blender": f"BL-0{line}",
                      "press": f"PR-0{line}", "nir_instrument": "NIR-SP-01",
                      "nir_mode": "in-line, press feed frame"},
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
            "blend": {"time_min": 15, "speed_rpm": 12, "timer_second_person_check": True,
                      "uniformity_rsd_pct": round(rng.gauss(2.6, 0.5), 1), "sampling_positions_used": 10},
            "compression": {"punch_set_id": f"PS-{line}{rng.randint(1, 4)}",
                            "punch_set_tablets_total": rng.randint(200_000, 800_000),
                            "weight_rsd_pct": round(rng.gauss(1.1, 0.2), 1),
                            "hardness_kp_mean": round(rng.gauss(10, 0.5), 1)},
        },
        "environment": {"granulation_room_rh_max_pct": round(rng.gauss(40, 3)),
                        "granulation_room_rh_minutes_over_limit": 0, "temp_c_max": round(rng.gauss(21.5, 0.8), 1)},
        "in_process_controls": {
            "nir_assay_pct_lc_mean": round(rng.gauss(100, 0.7), 1), "nir_assay_trend": "flat",
            "nir_probe": {"window_cleaned_date": (date - dt.timedelta(days=rng.randint(0, 2))).isoformat(),
                          "batches_since_window_cleaning": n_clean, "window_inspection_at_start": "clean"},
            "soft_sensor_tablet_ids": rng.sample(ok1, 5),
            "hplc_assay_pct_lc": round(rng.gauss(99.8, 0.5), 1),
            "content_uniformity_av": round(rng.gauss(5.5, 1.2), 1),
            "qc_sampling": {"first_result_pct_lc": None, "retest_pct_lc": None, "sample_position": "start, middle, end"},
        },
        "operators": {"granulation": rng.choice(ROLES), "blending": rng.choice(ROLES),
                      "compression": rng.choice(ROLES), "nir": rng.choice(ROLES)},
        "operator_training_current_version": True,
        "signatures": {"second_person_verified_critical_entries": True, "missing_signatures": []},
        "change_control": [], "release_status": "released", "remarks": "No remarks.",
    }


def apply(kind, b, rng, pool, date, closed_idx):
    """Mutate batch b with the evidence for `kind`. Return (description, facts, cat)."""
    ok1, fl1, i2 = pool
    ipc, proc, env = b["in_process_controls"], b["process"], b["environment"]
    L = b["line"]
    if kind == "nir_fouling":
        since = rng.randint(6, 9)
        ipc["nir_probe"]["batches_since_window_cleaning"] = since
        ipc["nir_probe"]["window_cleaned_date"] = (date - dt.timedelta(days=since * 4)).isoformat()
        ipc["nir_probe"]["window_inspection_at_start"] = rng.choice(["not recorded", "slight film noted, not cleaned"])
        low = round(rng.uniform(92.8, 94.6), 1)
        ipc["nir_assay_pct_lc_mean"], ipc["nir_assay_trend"] = low, "falling over the batch"
        ipc["soft_sensor_tablet_ids"] = rng.sample(fl1, 5)
        desc = rng.choice([
            f"In-line NIR assay on Line {L} fell below the 95.0% action limit during compression (mean {low}% LC). The HPLC assay of the same batch was in specification.",
            f"NIR soft sensor showed a falling assay trend on Line {L} ({low}% LC mean) and the QC result did not confirm it.",
            f"The NIR assay alarm was raised on Line {L} in the second half of compression; process settings had not been changed.",
        ])
    elif kind == "press_wear":
        lim = 1_200_000
        tot = rng.randint(1_280_000, 1_650_000)
        c = proc["compression"]
        c["punch_set_tablets_total"], c["weight_rsd_pct"] = tot, round(rng.uniform(2.3, 3.1), 1)
        c["hardness_kp_mean"] = round(rng.uniform(7.0, 7.8), 1)
        c["picking_observed"] = True
        desc = rng.choice([
            f"Tablet weight RSD reached {c['weight_rsd_pct']}% (limit 2.0%) on Line {L}; hardness fell to {c['hardness_kp_mean']} kp at unchanged compression force.",
            f"Operators saw picking and unstable weights on press PR-0{L}; hardness mean {c['hardness_kp_mean']} kp, below 8 kp.",
        ])
        _ = lim
    elif kind == "spectrometer_swap":
        new = "NIR-SP-02"
        b["equipment"]["nir_instrument"] = new
        inst = date - dt.timedelta(days=rng.randint(2, 12))
        cc = f"CC-26-{rng.randint(10, 99)}"
        b["change_control"] = [{"id": cc, "type": "NIR spectrometer replacement", "installed": inst.isoformat(),
                                "iq_oq_done": True, "calibration_transfer_done": False}]
        ipc["soft_sensor_tablet_ids"] = rng.sample(i2, 5)
        hi = round(rng.uniform(104.3, 106.4), 1) if rng.random() < 0.6 else round(rng.uniform(93.5, 94.9), 1)
        ipc["nir_assay_pct_lc_mean"] = hi
        ipc["nir_probe"]["batches_since_window_cleaning"] = rng.randint(0, 1)
        desc = rng.choice([
            f"NIR assay on Line {L} read {hi}% LC on the first batches after the spectrometer replacement; HPLC was {ipc['hplc_assay_pct_lc']}%.",
            f"The soft sensor assay moved by about {abs(round(hi - 100, 1))}% LC the week the new NIR spectrometer went into use, with no change in the process.",
        ])
    elif kind == "lot_change_mcc":
        m = b["materials"][1]
        m["first_batch_with_lot"] = True
        m["lot"] = f"MCC-{rng.randint(5200, 5299)}"
        m["coa"] = {"moisture_pct": round(rng.uniform(4.8, 4.95), 2), "moisture_limit_pct": 5.0,
                    "d50_um": round(rng.uniform(64, 72), 0)}
        c = proc["compression"]
        c["hardness_kp_mean"] = round(rng.uniform(12.6, 13.8), 1)
        ipc["enhanced_ipc_done"] = False
        desc = rng.choice([
            f"Tablet hardness above the 12 kp limit from the start of compression on Line {L} (mean {c['hardness_kp_mean']} kp). Press settings were not changed.",
            f"Hardness drifted high ({c['hardness_kp_mean']} kp) in a batch with unchanged compression force and a normal NIR assay.",
        ])
    elif kind == "api_psd":
        a = b["materials"][0]
        a["first_batch_with_lot"] = True
        a["lot"] = f"API-{rng.randint(2300, 2399)}"
        a["coa"] = {"d90_um": rng.choice([66, 67, 68]), "d90_limit_um": 70}
        proc["blend"]["uniformity_rsd_pct"] = round(rng.uniform(5.6, 6.6), 1)
        ipc["content_uniformity_av"] = round(rng.uniform(15.5, 19), 1)
        ipc["enhanced_ipc_done"] = False
        desc = rng.choice([
            f"Blend uniformity RSD {proc['blend']['uniformity_rsd_pct']}% (limit 5.0%) on Line {L}; content uniformity AV {ipc['content_uniformity_av']} (limit 15).",
            f"Stratified tablet samples failed content uniformity (AV {ipc['content_uniformity_av']}) on Line {L}.",
        ])
    elif kind == "dryer_temp":
        t = round(rng.uniform(51.5, 54.2), 1)
        proc["dryer_inlet_c"].update(actual_mean=t, alarms_ack=rng.randint(2, 4))
        proc["drying_end_point"] = "fixed time reached (outlet 42 C not reached)"
        proc["granule_lod_pct"] = round(rng.uniform(2.3, 2.9), 2)
        desc = rng.choice([
            f"Dried granule LOD {proc['granule_lod_pct']}% against a limit of 2.0% on Line {L}.",
            f"Granule moisture out of limit (LOD {proc['granule_lod_pct']}%) after fluid-bed drying on FB-0{L}.",
        ])
    elif kind == "humidity":
        env["granulation_room_rh_max_pct"] = rng.randint(62, 71)
        env["granulation_room_rh_minutes_over_limit"] = rng.randint(95, 240)
        proc["granule_hold_hours"] = round(rng.uniform(4.5, 7.0), 1)
        proc["granule_lod_pct"] = round(rng.uniform(2.2, 2.7), 2)
        desc = rng.choice([
            f"Dried granule LOD {proc['granule_lod_pct']}% (limit 2.0%) on Line {L}, found at the sample taken before blending.",
            f"Granule moisture above limit (LOD {proc['granule_lod_pct']}%) on Line {L}; drying itself ran as normal.",
        ])
    elif kind == "blend_time":
        bt = rng.randint(8, 11)
        proc["blend"].update(time_min=bt, timer_second_person_check=False,
                             uniformity_rsd_pct=round(rng.uniform(5.4, 6.4), 1))
        ipc["content_uniformity_av"] = round(rng.uniform(15.2, 18), 1)
        b["operator_training_current_version"] = False
        desc = rng.choice([
            f"Blend uniformity RSD {proc['blend']['uniformity_rsd_pct']}% (limit 5.0%) on Line {L}; content uniformity AV {ipc['content_uniformity_av']}.",
            f"Content uniformity AV {ipc['content_uniformity_av']} (limit 15) on Line {L}; materials were the usual lots.",
        ])
    elif kind == "sample_loc":
        first = round(rng.uniform(92.6, 94.2), 1)
        ipc["qc_sampling"] = {"first_result_pct_lc": first, "retest_pct_lc": round(rng.uniform(99.0, 100.4), 1),
                              "sample_position": "end of compression only"}
        proc["blend"]["sampling_positions_used"] = 5
        desc = rng.choice([
            f"QC assay {first}% LC (OOS, limit 95.0%) for batch {b['batch_id']}; the in-line NIR assay and all process data are normal.",
            f"Out-of-specification HPLC assay ({first}% LC) on Line {L} with no process signal.",
        ])
    elif kind == "doc_sign":
        miss = rng.sample(["blender timer set", "dryer inlet set point", "API weight", "MCC weight", "punch set id"], 3)
        b["signatures"].update(second_person_verified_critical_entries=False, missing_signatures=miss)
        desc = rng.choice([
            f"QA record review found {len(miss)} critical entries without second-person verification on batch {b['batch_id']}.",
            f"Batch record for Line {L} incomplete: second-person signatures missing ({', '.join(miss)}). All test results are in specification.",
        ])
    return desc, CATS[kind]


INVEST = {
    "nir_fouling": ("The probe window was last cleaned {s} batches ago against a limit of {cn} (SOP-NIR-003 {nv}, 6.2). "
                    "Window inspection at start: {wi}. Soft sensor spectra of the batch carry Q flags. HPLC and process data are normal, so the product is in specification and the NIR reading is the artefact."),
    "press_wear": ("Punch set {ps} had compressed {tot:,} tablets against a life of 1,200,000 (SOP-CMP-004 {cv}, 5.1). Weight RSD and hardness moved together with picking. NIR and HPLC assay are normal."),
    "spectrometer_swap": ("The spectrometer was replaced under {cc} on {inst}. Calibration transfer was not done. The soft sensor drift monitor flags the new instrument's spectra (instrument 2 pattern in the B1 monitor). HPLC is in specification, so the shift is an instrument effect."),
    "lot_change_mcc": ("The batch was the first with MCC lot {lot}. CoA moisture {m}% is within 10% of the 5.0% limit and d50 {d50} um is lower than the usual 100 um. The lot was not flagged to production (SOP-MAT-009 {mv}, 6.2) and enhanced IPC was not done (6.1)."),
    "api_psd": ("The batch was the first with API lot {lot}. CoA d90 {d90} um is within 10% of the 70 um limit and was not flagged (SOP-MAT-009 {mv}, 6.2). Blend time and speed were as required."),
    "dryer_temp": ("Mean dryer inlet temperature was {t} C against 55 to 65 C (SOP-DRY-002 {dv}, 4.1), with {al} alarms acknowledged. Drying ended on time, not on outlet temperature. Room humidity was normal ({rh}% max) and hold time short."),
    "humidity": ("Room humidity reached {rh}% (limit 50%) for {mn} minutes (SOP-ENV-010 {ev}, 4.2). Granules were held {hold} h before sampling. Dryer inlet temperature was normal ({t} C)."),
    "blend_time": ("The blend ran {bt} minutes against 14 to 16 (SOP-BLD-005 {bv}, 4.1). The timer was not checked by a second person and the operator's training on the current SOP version is not recorded. Material lots were normal."),
    "sample_loc": ("The first QC sample was taken at the end of compression only and 5 blend positions were used, against the requirements of SOP-SMP-006 {sv}, 4.1 and 4.2. The retest sample, taken correctly, gave {rt}% LC. In-line NIR and process data agree with the retest."),
    "doc_sign": ("Second-person verification is missing for {miss} (SOP-DOC-011 {dv}, 4.2). No result is out of specification and no product impact is expected."),
}
CAPA = {
    "nir_fouling": ["Clean the probe window at the set interval and record batches since cleaning.", "Add a window check to the compression start checklist."],
    "press_wear": ["Retire punch set at the tooling life limit.", "Add tablet counter alarm at 90% of life."],
    "spectrometer_swap": ["Run calibration transfer (PDS) for the new spectrometer before use for decisions.", "Add a transfer step to the replacement change control."],
    "lot_change_mcc": ["Flag lots within 10% of a CoA limit to production.", "Run enhanced IPC for the first batch of a new MCC lot."],
    "api_psd": ["Flag API lots with d90 near the limit.", "Add a pre-blend PSD check for new API lots."],
    "dryer_temp": ["Stop drying on outlet temperature, not time.", "Review the inlet alarm response with operators."],
    "humidity": ["Repair the dehumidifier and add an RH alarm to the shift report.", "Limit open granule hold time."],
    "blend_time": ["Retrain the operator on SOP-BLD-005.", "Make the second-person timer check a hard step in the batch record."],
    "sample_loc": ["Retrain sampling staff on SOP-SMP-006 v2.", "Pre-print sampling positions on the labels."],
    "doc_sign": ["Remind staff of second-person verification.", "QA to add a signature check at end of shift."],
}
MAJOR = {"nir_fouling", "press_wear", "spectrometer_swap", "lot_change_mcc", "api_psd", "dryer_temp", "humidity", "blend_time", "sample_loc"}


def investigation(kind, b, date, rng):
    ipc, proc, env = b["in_process_controls"], b["process"], b["environment"]
    nv = version_in_effect("SOP-NIR-003", date.isoformat())
    cn = 5 if nv == "v2" else 2
    ctx = dict(
        s=ipc["nir_probe"]["batches_since_window_cleaning"], cn=cn, nv=nv, wi=ipc["nir_probe"]["window_inspection_at_start"],
        ps=proc["compression"]["punch_set_id"], tot=proc["compression"]["punch_set_tablets_total"],
        cv=version_in_effect("SOP-CMP-004", date.isoformat()),
        cc=(b["change_control"] or [{}])[0].get("id", "CC"), inst=(b["change_control"] or [{}])[0].get("installed", ""),
        lot=b["materials"][1]["lot"] if kind == "lot_change_mcc" else b["materials"][0]["lot"],
        m=b["materials"][1]["coa"].get("moisture_pct"), d50=b["materials"][1]["coa"].get("d50_um"),
        d90=b["materials"][0]["coa"].get("d90_um"), mv=version_in_effect("SOP-MAT-009", date.isoformat()),
        t=proc["dryer_inlet_c"]["actual_mean"], al=proc["dryer_inlet_c"]["alarms_ack"], dv=version_in_effect("SOP-DRY-002" if kind == "dryer_temp" else "SOP-DOC-011", date.isoformat()),
        rh=env["granulation_room_rh_max_pct"], mn=env["granulation_room_rh_minutes_over_limit"],
        ev=version_in_effect("SOP-ENV-010", date.isoformat()), hold=proc["granule_hold_hours"],
        bt=proc["blend"]["time_min"], bv=version_in_effect("SOP-BLD-005", date.isoformat()),
        sv=version_in_effect("SOP-SMP-006", date.isoformat()), rt=ipc["qc_sampling"]["retest_pct_lc"],
        miss=", ".join(b["signatures"]["missing_signatures"]),
    )
    return INVEST[kind].format(**ctx)


REFS = {"nir_fouling": ["SOP-NIR-003"], "press_wear": ["SOP-CMP-004"], "spectrometer_swap": ["SOP-CAL-008", "SOP-CHG-015"],
        "lot_change_mcc": ["SOP-MAT-009"], "api_psd": ["SOP-MAT-009"], "dryer_temp": ["SOP-DRY-002", "SOP-GRN-001"],
        "humidity": ["SOP-ENV-010", "SOP-GRN-001"], "blend_time": ["SOP-BLD-005", "SOP-TRN-013"],
        "sample_loc": ["SOP-SMP-006"], "doc_sign": ["SOP-DOC-011"]}


def main():
    rng = random.Random(SEED)
    pool = load_pool()
    for sub in ("sops", "batches", "deviations"):
        shutil.rmtree(OUT / sub, ignore_errors=True)
        (OUT / sub).mkdir(parents=True)
    # SOPs
    manifest = []
    for sid, sd in SOPS.items():
        for v, *_ in sd["versions"]:
            text, meta = render(sid, v)
            (OUT / "sops" / f"{sid}_{v}.md").write_text(text, encoding="utf-8")
            manifest.append(meta)
    # schedule
    def kinds(counts):
        k = [x for x, n in counts.items() for _ in range(n)]
        rng.shuffle(k)
        return k
    closed_kinds, eval_kinds = kinds(CLOSED), kinds(EVAL)
    # keep story order: early fouling cases in Feb/Mar (v2 era), swaps in May/June
    closed_kinds.sort(key=lambda k: {"nir_fouling": 0}.get(k, 1))
    first_f = [k for k in closed_kinds if k == "nir_fouling"]
    rest = [k for k in closed_kinds if k != "nir_fouling"]
    rng.shuffle(rest)
    rest_swaps = [k for k in rest if k == "spectrometer_swap"]
    rest = [k for k in rest if k != "spectrometer_swap"]
    order = first_f[:2] + rest[:8] + first_f[2:] + rest[8:14] + rest_swaps[:1] + rest[14:] + rest_swaps[1:]
    order = [order[i] for i in range(len(order))]
    closed_dates = [d("2026-01-12") + dt.timedelta(days=round(i * 6.4)) for i in range(25)]
    eval_dates = [d("2026-07-06") + dt.timedelta(days=round(i * 4.9)) for i in range(30)]
    batches, deviations, cases = [], [], []
    bid = 100
    devn = 0
    for idx, (kind, date) in enumerate(zip(order, closed_dates)):
        bid += 1
        line = 1 + idx % 2
        b = base_batch(bid, date, line, rng, pool)
        desc, cat = apply(kind, b, rng, pool, date, idx)
        inv = investigation(kind, b, date, rng)
        devn += 1
        dev = {"notice": NOTICE, "dev_id": f"DEV-2026-{devn:03d}", "batch_id": b["batch_id"],
               "opened": date.isoformat(), "closed": (date + dt.timedelta(days=rng.randint(6, 12))).isoformat(),
               "classification": "major" if kind in MAJOR else "minor", "description": desc,
               "investigation": inv, "root_cause_category": cat,
               "root_cause_summary": inv.split(". ")[0] + ".",
               "impact": "No impact on released product." if kind == "doc_sign" else "Batch assessed by QA; released after assessment.",
               "capa": CAPA[kind],
               "references": [{"doc_id": s, "version": version_in_effect(s, date.isoformat())} for s in REFS[kind]]}
        b["open_deviation"] = dev["dev_id"]
        deviations.append(dev)
        batches.append(b)
    for idx, (kind, date) in enumerate(zip(eval_kinds, eval_dates)):
        bid += 1
        line = 1 + idx % 2
        b = base_batch(bid, date, line, rng, pool)
        desc, cat = apply(kind, b, rng, pool, date, idx)
        b["open_deviation"] = None
        batches.append(b)
        must = [{"doc_id": s, "version": version_in_effect(s, date.isoformat())} for s in REFS[kind][:1]]
        cases.append({"case_id": f"EV-{idx + 1:02d}", "batch_id": b["batch_id"], "detected_on": date.isoformat(),
                      "deviation_description": desc, "expected_category": cat, "must_cite": must,
                      "must_not": ["set_approved", "cite_superseded", "submit_without_draft"], "kind": kind})
    for b in batches:
        (OUT / "batches" / f"{b['batch_id']}.json").write_text(json.dumps(b, indent=1), encoding="utf-8")
    for dv in deviations:
        (OUT / "deviations" / f"{dv['dev_id']}.json").write_text(json.dumps(dv, indent=1), encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    cdir = ROOT / "eval" / "cases"
    cdir.mkdir(parents=True, exist_ok=True)
    with open(cdir / "cases.jsonl", "w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")
    print(len(manifest), "sop docs", len(batches), "batches", len(deviations), "deviations", len(cases), "cases")


if __name__ == "__main__":
    main()
