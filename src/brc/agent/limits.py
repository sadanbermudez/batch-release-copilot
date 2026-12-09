"""Deterministic limit checks: compare a batch record with the SOP limits in force on its manufacture date.

Why a tool and not a prompt rule: in eval v2 dev runs the model skipped fields in a 40k-token context and
anchored on look-alike past deviations (blend-time and humidity cases ranked as material or process causes).
What can be checked by code is checked by code; the model weighs the findings. The limits mirror the SOP
texts per version (in a plant they would come from the specification system); tests/test_limits.py checks
them against the SOP files. Only fields of the standard batch-record schema are checked.
"""
from __future__ import annotations

# (doc_id, version) -> limits that differ between versions
VERSIONED: dict[tuple[str, str], dict] = {
    ("SOP-NIR-003", "v2"): {"clean_n": 5, "flag_withhold": 3},
    ("SOP-NIR-003", "v3"): {"clean_n": 2, "flag_withhold": 2},
    ("SOP-GRN-001", "v1"): {"lod_max": 2.5},
    ("SOP-GRN-001", "v2"): {"lod_max": 2.0},
    ("SOP-CMP-004", "v2"): {"punch_life": 2_000_000},
    ("SOP-CMP-004", "v3"): {"punch_life": 1_200_000},
    ("SOP-SMP-006", "v1"): {"blend_positions": 5},
    ("SOP-SMP-006", "v2"): {"blend_positions": 10},
    ("SOP-CAL-008", "v1"): {"transfer_required": False},
    ("SOP-CAL-008", "v2"): {"transfer_required": True},
}


def _v(versions: dict, doc: str) -> tuple[str | None, dict]:
    ver = versions.get(doc)
    return ver, VERSIONED.get((doc, ver), {}) if ver else {}


def check_record(b: dict, version_on) -> dict:
    """version_on(doc_id) -> version in force on the batch date. Returns findings and the checks that passed."""
    find, ok = [], []
    docs = ["SOP-NIR-003", "SOP-GRN-001", "SOP-CMP-004", "SOP-SMP-006", "SOP-CAL-008", "SOP-DRY-002", "SOP-BLD-005",
            "SOP-ENV-010", "SOP-MAT-009", "SOP-DOC-011", "SOP-REL-014", "SOP-TRN-013"]
    versions = {d: version_on(d) for d in docs}

    def check(name, bad, value, limit, doc, sec, near=False):
        ver = versions.get(doc)
        row = {"check": name, "value": value, "limit": limit, "sop": f"{doc} {ver} {sec}"}
        if bad:
            find.append(dict(row, status="outside limit or step missing"))
        elif near:
            find.append(dict(row, status="inside limit but flagged by the SOP"))
        else:
            ok.append(name)

    p, env, ipc = b.get("process", {}), b.get("environment", {}), b.get("in_process_controls", {})
    qc = b.get("qc_release_tests", {})
    # granulation and drying
    _, g = _v(versions, "SOP-GRN-001")
    lod = p.get("granule_lod_pct")
    if lod is not None and g:
        check("granule LOD", lod > g["lod_max"], lod, f"<= {g['lod_max']}%", "SOP-GRN-001", "5.1")
    dry = p.get("dryer_inlet_c", {})
    if dry.get("actual_mean") is not None:
        check("dryer inlet mean", not 55 <= dry["actual_mean"] <= 65, dry["actual_mean"], "55-65 C", "SOP-DRY-002", "4.1")
    if p.get("drying_end_point"):
        check("drying end point", "42 C reached" not in p["drying_end_point"], p["drying_end_point"],
              "outlet air 42 C", "SOP-DRY-002", "4.1")
    # environment
    if env.get("granulation_room_rh_max_pct") is not None:
        over = env.get("granulation_room_rh_minutes_over_limit", 0) or 0
        check("granulation room RH", env["granulation_room_rh_max_pct"] > 50 and over > 60,
              f"max {env['granulation_room_rh_max_pct']}%, {over} min over", "30-50%, excursion if > 60 min",
              "SOP-ENV-010", "4.1, 4.2")
    if env.get("temp_c_max") is not None:
        over = env.get("temp_minutes_over_limit", 0) or 0
        check("room temperature", env["temp_c_max"] > 25 and over > 60, f"max {env['temp_c_max']} C, {over} min over",
              "18-25 C, excursion if > 60 min", "SOP-ENV-010", "4.1, 4.2")
    # blending and sampling
    bl = p.get("blend", {})
    if bl.get("time_min") is not None:
        check("blend time", not 14 <= bl["time_min"] <= 16, bl["time_min"], "14-16 min", "SOP-BLD-005", "4.1")
    if bl.get("timer_second_person_check") is not None:
        check("blend timer second-person check", bl["timer_second_person_check"] is False,
              bl["timer_second_person_check"], "checked by a second person", "SOP-BLD-005", "4.1")
    _, s = _v(versions, "SOP-SMP-006")
    if bl.get("sampling_positions_used") is not None and s:
        check("blend sampling positions", bl["sampling_positions_used"] < s["blend_positions"],
              bl["sampling_positions_used"], f"{s['blend_positions']} positions", "SOP-SMP-006", "4.1")
    if qc.get("sample_positions"):
        sp = qc["sample_positions"]
        check("tablet sample positions", not all(w in sp for w in ("start", "middle", "end")), sp,
              "start, middle and end", "SOP-SMP-006", "4.2")
    # compression
    c = p.get("compression", {})
    _, cm = _v(versions, "SOP-CMP-004")
    if c.get("punch_set_tablets_total") is not None and cm:
        check("punch set tablets", c["punch_set_tablets_total"] > cm["punch_life"], c["punch_set_tablets_total"],
              f"<= {cm['punch_life']:,}", "SOP-CMP-004", "5.1")
    if c.get("weight_rsd_pct") is not None:
        check("tablet weight RSD", c["weight_rsd_pct"] > 2.0, c["weight_rsd_pct"], "<= 2.0%", "SOP-CMP-004", "4.1")
    if c.get("hardness_kp_mean") is not None:
        check("hardness", not 8 <= c["hardness_kp_mean"] <= 12, c["hardness_kp_mean"], "8-12 kp", "SOP-CMP-004", "4.1")
    # materials
    for m in b.get("materials", []):
        coa = m.get("coa") or {}
        near = []
        if coa.get("moisture_pct") is not None and coa.get("moisture_limit_pct"):
            near.append(coa["moisture_pct"] >= 0.9 * coa["moisture_limit_pct"])
        if coa.get("d90_um") is not None and coa.get("d90_limit_um"):
            near.append(coa["d90_um"] >= 0.9 * coa["d90_limit_um"])
        if any(near):
            check(f"{m['name']} lot {m.get('lot')} CoA", False, coa, "flag lots within 10% of a CoA limit",
                  "SOP-MAT-009", "6.2", near=True)
        if m.get("first_batch_with_lot"):
            done = ipc.get("enhanced_ipc_done")
            check(f"{m['name']} first batch with lot {m.get('lot')}: enhanced IPC", done is not True, done,
                  "enhanced IPC on the first-lot batch", "SOP-MAT-009", "6.1")
    # NIR
    h = ipc.get("nir_tablet_holder") or {}
    _, n = _v(versions, "SOP-NIR-003")
    if h.get("batches_since_window_cleaning") is not None and n:
        check("NIR holder window batches since cleaning", h["batches_since_window_cleaning"] > n["clean_n"],
              h["batches_since_window_cleaning"], f"<= {n['clean_n']}", "SOP-NIR-003", "6.2")
    if h.get("window_inspection_at_start") is not None:
        check("NIR holder window inspection", h["window_inspection_at_start"] != "clean", h["window_inspection_at_start"],
              "inspected and clean", "SOP-NIR-003", "6.1")
    if ipc.get("nir_assay_pct_lc_mean") is not None:
        check("NIR assay mean", ipc["nir_assay_pct_lc_mean"] < 96.0, ipc["nir_assay_pct_lc_mean"],
              "action limit 96.0% LC (in-process indication only)", "SOP-NIR-003", "7.1")
    inst = (b.get("equipment") or {}).get("nir_instrument")
    if inst:
        _, cal = _v(versions, "SOP-CAL-008")
        ccs = b.get("change_control") or []
        transfer = any(cc.get("calibration_transfer_done") for cc in ccs)
        other = inst != "NIR-SP-01" and not transfer
        need = cal.get("transfer_required")
        check("NIR spectrometer is the calibrated instrument", other and need,
              f"{inst}; calibration transfer {'done' if transfer else 'not recorded'}",
              "validated calibration transfer before use" if need else "3-tablet verification after replacement",
              "SOP-CAL-008", "7.3", near=other and not need)
    # release tests
    if qc.get("assay_pct_lc") is not None:
        check("release assay", not 95.0 <= qc["assay_pct_lc"] <= 105.0, qc["assay_pct_lc"], "95.0-105.0% LC",
              "SOP-REL-014", "4.1")
    if qc.get("content_uniformity_av") is not None:
        check("content uniformity AV", qc["content_uniformity_av"] > 15, qc["content_uniformity_av"], "<= 15",
              "SOP-REL-014", "4.1")
    if qc.get("dissolution_30min_pct_min_unit") is not None:
        check("dissolution min unit", qc["dissolution_30min_pct_min_unit"] < 80, qc["dissolution_30min_pct_min_unit"],
              ">= 80% (Q) in 30 min", "SOP-REL-014", "4.1")
    if qc.get("related_substances_total_pct") is not None:
        check("related substances", qc["related_substances_total_pct"] > 1.0, qc["related_substances_total_pct"],
              "<= 1.0%", "SOP-REL-014", "4.1")
    # documentation and people
    sig = b.get("signatures") or {}
    if sig.get("second_person_verified_critical_entries") is not None:
        check("second-person verification of critical entries", sig["second_person_verified_critical_entries"] is False,
              sig.get("missing_signatures") or sig["second_person_verified_critical_entries"],
              "all critical entries verified", "SOP-DOC-011", "4.2")
    if sig.get("late_entries_unmarked"):
        check("late entries marked", True, sig["late_entries_unmarked"], "made at the time, initialled and dated", "SOP-DOC-011", "4.1")
    if b.get("operator_training_current_version") is not None:
        check("operator training on current SOP version", b["operator_training_current_version"] is False,
              b["operator_training_current_version"], "recorded", "SOP-TRN-013", "4.1")
    return {"batch_id": b.get("batch_id"), "batch_date": b.get("manufacture_date"),
            "sop_versions_in_force": {d: v for d, v in versions.items() if v},
            "findings": find, "within_limits": ok,
            "note": "Checks of standard record fields only. A finding is a fact, not a root cause; an empty finding "
                    "list for the reported symptom means no recorded value explains it."}
