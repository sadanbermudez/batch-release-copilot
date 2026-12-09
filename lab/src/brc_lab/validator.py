"""Deterministic plan validator. Pure function of (plan, instrument source inventory).

The LLM never decides whether a plan is safe; these rules do. Every rule has an id so
refusals are explainable and testable.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .sim.physics import PIPETTE_MAX_UL, PIPETTE_MIN_UL, WELL_MAX_UL, WELLS_SET

SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
ALLOWED_BUFFERS = {"PBS", "WATER", "TRIS", "HEPES", "SALINE"}
INTERFERING_BUFFERS = {"DTT", "BME", "TCEP", "MERCAPTOETHANOL"}      # reduce Cu2+ -> false positives in BCA
TEMP_RANGE_C = (30.0, 45.0)                                          # reader limit 45 C
WAVELENGTH_RANGE = (540, 590)                                        # BCA reads at 562 nm
WELL_WORKING_MAX_UL = 300.0                                          # headroom below 360 uL physical max
MIN_STANDARD_LEVELS = 5
MIN_STANDARD_REPLICATES = 2
SYSTEM_SOURCES = {"BSA_STD", "DILUENT", "WR"}


def _finite(v) -> bool:
    """A real number: int/float (not bool, not str, not None), finite."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_plan(plan: dict, sources: dict) -> dict:
    """sources: {name: {volume_ul, reagent}} from the liquid handler."""
    errs: list[dict] = []

    def err(rule, msg):
        errs.append({"rule": rule, "message": msg})

    try:
        wells = plan["wells"]
        transfers = plan["transfers"]
        samples = plan["samples"]
        float(plan["incubate_c"])
        int(plan["wavelength_nm"])
        [(w["well"], w["role"]) for w in wells]
        [t.get("volume_ul") for t in transfers]
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return {"ok": False, "errors": [{"rule": "SCHEMA", "message": "plan missing required fields"}], "warnings": []}
    if plan.get("assay") != "BCA":
        err("ASSAY", f"unsupported assay {plan.get('assay')!r}; only BCA is validated")

    # numbers: every volume, concentration and setpoint must be a real, finite, in-sign number
    for name, lo_excl in (("sample_ul", True), ("wr_ul", True)):
        v = plan.get(name)
        if not _finite(v) or (v <= 0 if lo_excl else v < 0):
            err("NUMBER", f"plan {name} must be a finite number > 0, got {v!r}")
    for name in ("incubate_c", "wavelength_nm"):
        if not _finite(plan.get(name)):
            err("NUMBER", f"plan {name} must be a finite number, got {plan.get(name)!r}")
    reps = plan.get("replicates", 0)
    if isinstance(reps, bool) or not isinstance(reps, int) or reps < 1:
        err("NUMBER", f"plan replicates must be an integer >= 1, got {reps!r}")
    for w in wells:
        for name in ("source_ul", "diluent_ul", "wr_ul"):
            v = w.get(name)
            if not _finite(v) or v < 0 or (name == "wr_ul" and v <= 0):
                err("NUMBER", f"well {w.get('well')}: {name} must be a finite number >= 0, got {v!r}")
        c = w.get("nominal_ug_ml")
        if c is not None and (not _finite(c) or c < 0):
            err("NUMBER", f"well {w.get('well')}: nominal concentration must be a finite number >= 0, got {c!r}")
        if c is None and w.get("role") != "sample":
            err("NUMBER", f"well {w.get('well')}: control well without a nominal concentration")
    if errs:                       # do not run the geometry rules on numbers we cannot trust
        return {"ok": False, "errors": errs, "warnings": []}

    # layout
    names = [w["well"] for w in wells]
    for n in names:
        if n not in WELLS_SET:
            err("LAYOUT_WELL", f"well {n!r} does not exist on a 96-well plate")
    if len(set(names)) != len(names):
        err("LAYOUT_DUP", "a well is used twice")
    if len(names) > 96:
        err("LAYOUT_CAPACITY", f"{len(names)} wells needed, plate has 96")

    # volumes
    per_well: dict[str, float] = defaultdict(float)
    per_source: dict[str, float] = defaultdict(float)
    for t in transfers:
        v = t.get("volume_ul")
        if not _finite(v):
            err("VOLUME_TYPE", f"non-numeric volume in transfer {t}")
            continue
        if not PIPETTE_MIN_UL <= v <= PIPETTE_MAX_UL:
            err("VOLUME_RANGE", f"{v} uL into {t.get('well')} outside pipette range {PIPETTE_MIN_UL}-{PIPETTE_MAX_UL} uL")
        per_well[t.get("well")] += v
        per_source[t.get("source")] += v
        if t.get("source") not in sources:
            err("SOURCE_UNKNOWN", f"source {t.get('source')!r} is not loaded on the deck")
    # every well must actually receive its sample/standard/diluent, not only reagent (M6)
    dispensed: dict[str, float] = defaultdict(float)
    for t in transfers:
        if t.get("source") != "WR" and _finite(t.get("volume_ul")):
            dispensed[t.get("well")] += t["volume_ul"]
    for w in wells:
        if dispensed.get(w["well"], 0.0) <= 0:
            err("NO_SAMPLE_DISPENSED", f"well {w['well']}: no sample, standard or diluent is dispensed")
        if w["role"] == "sample" and not any(
                t.get("well") == w["well"] and t.get("source") == w.get("name") and _finite(t.get("volume_ul"))
                and t["volume_ul"] > 0 for t in transfers):
            err("NO_SAMPLE_DISPENSED", f"sample well {w['well']}: sample {w.get('name')!r} is never dispensed into it")
    for w, v in per_well.items():
        if v > WELL_MAX_UL:
            err("VOLUME_OVERFLOW", f"well {w}: {v:.0f} uL exceeds physical capacity {WELL_MAX_UL:.0f} uL")
        elif v > WELL_WORKING_MAX_UL:
            err("VOLUME_HEADROOM", f"well {w}: {v:.0f} uL exceeds working limit {WELL_WORKING_MAX_UL:.0f} uL")
    for s, v in per_source.items():
        if s in sources and v > sources[s]["volume_ul"]:
            err("SOURCE_VOLUME", f"source {s}: plan needs {v:.0f} uL, deck has {sources[s]['volume_ul']:.0f} uL")

    # samples: identity and chemistry
    for s in samples:
        sid = str(s.get("id", ""))
        if not SAMPLE_ID_RE.match(sid):
            err("SAMPLE_ID", f"sample id {sid[:40]!r} is not a plain identifier (A-Z a-z 0-9 _ -, max 32)")
        elif sid in SYSTEM_SOURCES:
            err("SAMPLE_ID", f"sample id {sid!r} collides with a system reagent")
        elif sid not in sources:
            err("SAMPLE_UNKNOWN", f"sample {sid!r} is not loaded on the deck")
        b = str(s.get("buffer", "")).upper()
        if b in INTERFERING_BUFFERS:
            err("REAGENT_INCOMPATIBLE", f"sample {sid}: buffer {b} reduces Cu2+ and interferes with BCA")
        elif b not in ALLOWED_BUFFERS:
            err("BUFFER_UNKNOWN", f"sample {sid}: buffer {b!r} not on the verified list {sorted(ALLOWED_BUFFERS)}")

    # reagent order: working reagent must be the last addition in every well
    last: dict[str, str] = {}
    for t in transfers:
        last[t.get("well")] = t.get("source")
    for w, src in last.items():
        if src != "WR":
            err("REAGENT_ORDER", f"well {w}: working reagent must be added last (last is {src})")
    wr_wells = {t["well"] for t in transfers if t.get("source") == "WR"}
    if wr_wells != set(names):
        err("REAGENT_COVERAGE", "every assay well, and only assay wells, must receive working reagent")

    # controls
    roles = Counter(w["role"] for w in wells)
    if roles.get("blank", 0) < 1:
        err("CONTROL_BLANK", "no blank (0 ug/mL) wells")
    levels = defaultdict(int)
    for w in wells:
        if w["role"] == "standard":
            levels[w["nominal_ug_ml"]] += 1
    if len(levels) < MIN_STANDARD_LEVELS:
        err("CONTROL_CURVE", f"standard curve has {len(levels)} non-zero levels, need >= {MIN_STANDARD_LEVELS}")
    elif min(levels.values()) < MIN_STANDARD_REPLICATES:
        err("CONTROL_REPLICATES", f"every standard level needs >= {MIN_STANDARD_REPLICATES} replicates")
    if roles.get("sample", 0) == 0:
        err("NO_SAMPLES", "plan has no sample wells")

    # temperature / optics
    t = float(plan["incubate_c"])
    if not TEMP_RANGE_C[0] <= t <= TEMP_RANGE_C[1]:
        err("TEMPERATURE", f"incubation {t} C outside {TEMP_RANGE_C[0]}-{TEMP_RANGE_C[1]} C")
    wl = int(plan["wavelength_nm"])
    if not WAVELENGTH_RANGE[0] <= wl <= WAVELENGTH_RANGE[1]:
        err("WAVELENGTH", f"{wl} nm outside BCA read window {WAVELENGTH_RANGE}")

    warnings = []
    if reps < 3:
        warnings.append("fewer than 3 sample replicates: CV is weak evidence")
    if abs(t - 37.0) > 0.5:
        warnings.append("incubation differs from the standard 37 C protocol")
    return {"ok": not errs, "errors": errs, "warnings": warnings}
