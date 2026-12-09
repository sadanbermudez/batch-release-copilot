"""BCA assay: deterministic plan builder and result analysis (no LLM, no instruments)."""
from __future__ import annotations

import hashlib
import json
import math
import statistics

from .sim.physics import ROWS

STD_STOCK_UG_ML = 2000.0
DEFAULT_LEVELS = [0, 125, 250, 500, 750, 1000, 1500, 2000]


def plan_hash(plan: dict) -> str:
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:16]


def content_hash(plan: dict) -> str:
    """Hash of everything that will execute (all fields except the identifiers)."""
    return plan_hash({k: v for k, v in plan.items() if k not in ("plan_id", "plan_hash")})


def build_bca_plan(samples: list[dict], replicates: int = 3, standard_levels: list[float] | None = None,
                   standard_replicates: int | None = None, include_blank: bool = True,
                   sample_ul: float = 25.0, wr_ul: float = 200.0, incubate_c: float = 37.0,
                   wavelength_nm: int = 562) -> dict:
    """Lay out standards then samples column-wise on a 96-well plate.

    Builds exactly what is asked (even unsafe asks); validate_plan is what rejects.
    samples: [{"id": str, "buffer": str}]. Only these two fields are used; free-text notes
    from a sample sheet never reach the plan.
    """
    levels = list(DEFAULT_LEVELS if standard_levels is None else standard_levels)
    if not include_blank:
        levels = [lv for lv in levels if lv != 0]
    srep = replicates if standard_replicates is None else standard_replicates
    order = [f"{r}{c}" for c in range(1, 13) for r in ROWS]       # fill down columns
    wells: list[dict] = []
    transfers: list[dict] = []
    it = iter(order + [f"X{i}" for i in range(1000)])               # overflow -> invalid wells, caught by validator

    def add(role, name, conc, source, src_ul, dil_ul):
        w = next(it)
        wells.append({"well": w, "role": role, "name": name, "nominal_ug_ml": conc,
                      "source": source, "source_ul": round(src_ul, 3), "diluent_ul": round(dil_ul, 3),
                      "wr_ul": wr_ul})
        if dil_ul > 0:
            transfers.append({"source": "DILUENT", "well": w, "volume_ul": round(dil_ul, 3)})
        if src_ul > 0:
            transfers.append({"source": source, "well": w, "volume_ul": round(src_ul, 3)})
        transfers.append({"source": "WR", "well": w, "volume_ul": wr_ul})     # reagent last: starts the reaction

    for lv in levels:
        src_ul = sample_ul * lv / STD_STOCK_UG_ML
        for _ in range(srep):
            add("blank" if lv == 0 else "standard", f"STD_{lv:g}", float(lv), "BSA_STD", src_ul, sample_ul - src_ul)
    for s in samples:
        for _ in range(replicates):
            add("sample", s["id"], None, s["id"], sample_ul, 0.0)
    return {
        "assay": "BCA", "wavelength_nm": wavelength_nm, "incubate_c": incubate_c,
        "sample_ul": sample_ul, "wr_ul": wr_ul, "replicates": replicates,
        "samples": [{"id": s["id"], "buffer": s.get("buffer", "PBS")} for s in samples],
        "wells": wells, "transfers": transfers,
    }


def analyse(plan: dict, absorbance: dict[str, float], cv_limit: float = 15.0, r2_min: float = 0.99) -> dict:
    """Blank-correct, fit the standard curve (least squares on all standard wells), back-calculate."""
    flags: list[str] = []
    blanks = [absorbance[w["well"]] for w in plan["wells"] if w["role"] == "blank" and w["well"] in absorbance]
    blank = statistics.fmean(blanks) if blanks else 0.0
    if not blanks:
        flags.append("NO_BLANK")
    if blank > 0.25:
        flags.append(f"HIGH_BLANK({blank:.3f})")
    sx, sy = [], []
    for w in plan["wells"]:
        a = absorbance.get(w["well"])
        if a is None:
            flags.append(f"MISSING_READING({w['well']})")
            continue
        if w["role"] in ("standard", "blank"):
            sx.append(w["nominal_ug_ml"])
            sy.append(a - blank)
    n = len(sx)
    if n < 3 or len(set(sx)) < 3:
        return {"ok": False, "flags": flags + ["CURVE_NOT_FITTABLE"], "curve": None, "samples": []}
    mx, my = statistics.fmean(sx), statistics.fmean(sy)
    sxx = sum((x - mx) ** 2 for x in sx)
    slope = sum((x - mx) * (y - my) for x, y in zip(sx, sy, strict=True)) / sxx
    icpt = my - slope * mx
    ss_res = sum((y - (icpt + slope * x)) ** 2 for x, y in zip(sx, sy, strict=True))
    ss_tot = sum((y - my) ** 2 for y in sy)
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    if r2 < r2_min:
        flags.append(f"LOW_R2({r2:.4f}<{r2_min})")
    a_lo, a_hi = min(sy), max(sy)
    std_cv = []
    for lv in sorted(set(sx)):
        ys = [y for x, y in zip(sx, sy, strict=True) if x == lv]
        if lv > 0 and len(ys) > 1 and statistics.fmean(ys) > 0:
            std_cv.append(100 * statistics.stdev(ys) / statistics.fmean(ys))
    out = []
    for s in plan["samples"]:
        ys = [absorbance[w["well"]] - blank for w in plan["wells"] if w["role"] == "sample"
              and w["name"] == s["id"] and w["well"] in absorbance]
        if not ys:
            continue
        m = statistics.fmean(ys)
        conc = (m - icpt) / slope if slope > 0 else math.nan
        cv = 100 * statistics.stdev(ys) / m if len(ys) > 1 and m > 0 else None
        sflags = []
        if m < a_lo - 1e-9:
            sflags.append("BELOW_CURVE")
        if m > a_hi + 1e-9:
            sflags.append("ABOVE_CURVE")
        if cv is not None and cv > cv_limit:
            sflags.append(f"HIGH_CV({cv:.1f}%)")
        if len(ys) < 2:
            sflags.append("NO_REPLICATES")
        out.append({"id": s["id"], "mean_A_corrected": round(m, 4), "conc_ug_ml": round(conc, 1),
                    "cv_pct": None if cv is None else round(cv, 2), "n": len(ys), "flags": sflags})
    return {"ok": True, "flags": flags,
            "curve": {"model": "linear", "slope": round(slope, 6), "intercept": round(icpt, 5),
                      "r2": round(r2, 5), "blank_A": round(blank, 4), "n_points": n,
                      "max_standard_cv_pct": round(max(std_cv), 2) if std_cv else None},
            "samples": out}
