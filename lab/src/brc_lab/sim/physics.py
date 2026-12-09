"""Pure simulation models (no SiLA, no I/O) so the physics is unit-testable.

Plate reader: Beer-Lambert absorbance A = eps * c * l, with path length l = V / area
for a flat-bottom 96-well plate, plus a small stray-light roll-off at high A,
Gaussian read noise (additive + proportional) and injectable faults.

Liquid handler: tracks per-well volume and composition, enforces volume limits.
"""
from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field

ROWS = "ABCDEFGH"
COLS = range(1, 13)
WELLS = [f"{r}{c}" for r in ROWS for c in COLS]

WELL_AREA_CM2 = 0.32          # flat-bottom 96-well, ~0.32 cm^2
WELL_MAX_UL = 360.0           # physical well capacity
PIPETTE_MIN_UL = 1.0
PIPETTE_MAX_UL = 200.0
# Effective extinction of the BCA chromophore per (ug/mL protein in well) per cm.
EPS_BCA = 0.0129
BLANK_A_PER_CM = 0.09         # working reagent background per cm path (A562)
STRAY_LIGHT = 1e-3
NOISE_ABS = 0.003
NOISE_REL = 0.008


class InstrumentError(Exception):
    """Raised for simulated device faults; `code` maps to a SiLA DefinedExecutionError."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def valid_well(w: str) -> bool:
    return w in WELLS_SET


WELLS_SET = set(WELLS)


@dataclass
class WellContent:
    volume_ul: float = 0.0
    protein_ug: float = 0.0       # mass of protein in the well
    reagent_ul: float = 0.0       # volume of working reagent (BCA WR)

    @property
    def protein_ug_ml(self) -> float:
        return self.protein_ug / (self.volume_ul / 1000.0) if self.volume_ul > 0 else 0.0


def beer_lambert(eps: float, conc: float, path_cm: float) -> float:
    return eps * conc * path_cm


def true_absorbance(w: WellContent) -> float:
    """Noise-free absorbance of a well (wavelength fixed at 562 nm for BCA)."""
    if w.volume_ul <= 0:
        return 0.0
    path = w.volume_ul / 1000.0 / WELL_AREA_CM2          # cm
    blank = BLANK_A_PER_CM * path * (w.reagent_ul / w.volume_ul)
    signal = beer_lambert(EPS_BCA, w.protein_ug_ml, path) * (w.reagent_ul / w.volume_ul)
    a = blank + signal
    # stray light causes the measured A to roll off at high absorbance
    return math.log10((1 + STRAY_LIGHT) / (10 ** (-a) + STRAY_LIGHT))


@dataclass
class PlateReaderSim:
    seed: int = 0
    ramp_c_per_s: float = 5.0           # fast by default so tests/demo are quick
    ambient_c: float = 22.0
    lid_open: bool = False
    fault_next: str | None = None       # "lid_open" | "temperature" | "busy" -> one-shot
    state: str = "idle"                 # idle | busy | error
    plate: dict[str, WellContent] = field(default_factory=dict)
    _target_c: float | None = None
    _t_set: float = 0.0
    clock: Callable[[], float] = time.monotonic   # injectable for tests
    rng: random.Random = field(init=False)

    def __post_init__(self):
        self.rng = random.Random(self.seed)

    # --- temperature -------------------------------------------------
    def now(self) -> float:
        return self.clock()

    def set_temperature(self, target_c: float):
        if not 20.0 <= target_c <= 45.0:
            raise InstrumentError("InvalidParameter", f"target {target_c} C outside 20-45 C")
        self._current_c_cache = self.current_temperature()
        self._target_c = target_c
        self._t_set = self.now()

    def current_temperature(self) -> float:
        if self._target_c is None:
            return self.ambient_c
        start = getattr(self, "_current_c_cache", self.ambient_c)
        dt = self.now() - self._t_set
        delta = self.ramp_c_per_s * dt
        if self._target_c >= start:
            return min(self._target_c, start + delta)
        return max(self._target_c, start - delta)

    def temperature_reached(self, tol: float = 0.5) -> bool:
        return self._target_c is None or abs(self.current_temperature() - self._target_c) <= tol

    # --- plate -------------------------------------------------------
    def load_plate(self, plate: dict[str, WellContent]):
        if self.state == "busy":
            raise InstrumentError("DeviceBusy", "reader is busy")
        self.plate = plate

    def read_absorbance(self, wavelength_nm: int, wells: list[str] | None = None) -> dict[str, float]:
        fault, self.fault_next = self.fault_next, None
        if self.state == "busy":
            raise InstrumentError("DeviceBusy", "reader is busy")
        if fault == "lid_open" or self.lid_open:
            self.state = "error"
            raise InstrumentError("LidOpen", "plate reader lid is open")
        if fault == "temperature" or not self.temperature_reached():
            self.state = "error"
            raise InstrumentError(
                "TemperatureNotReached",
                f"incubation target {self._target_c} C not reached (now {self.current_temperature():.1f} C)")
        if not 400 <= wavelength_nm <= 750:
            raise InstrumentError("InvalidParameter", "wavelength must be 400-750 nm")
        if not self.plate:
            raise InstrumentError("NoPlate", "no plate loaded")
        wells = wells or sorted(self.plate, key=lambda w: (w[0], int(w[1:])))
        out = {}
        for w in wells:
            a = true_absorbance(self.plate.get(w, WellContent()))
            if a > 0:
                a += self.rng.gauss(0, NOISE_ABS) + self.rng.gauss(0, NOISE_REL * a)
            out[w] = max(0.0, round(a, 4))
        self.state = "idle"
        return out

    def recover(self):
        self.state = "idle"
        self.lid_open = False


@dataclass
class LiquidHandlerSim:
    """Sources are named reservoirs: sample IDs, 'BSA_STD' (2000 ug/mL), 'WR', 'DILUENT'."""
    sources: dict[str, dict] = field(default_factory=dict)
    state: str = "idle"
    fault_next: str | None = None
    plate: dict[str, WellContent] = field(default_factory=dict)
    dispense_count: int = 0

    def __post_init__(self):
        defaults = {
            "BSA_STD": {"protein_ug_ml": 2000.0, "reagent": False, "volume_ul": 5000.0},
            "DILUENT": {"protein_ug_ml": 0.0, "reagent": False, "volume_ul": 20000.0},
            "WR": {"protein_ug_ml": 0.0, "reagent": True, "volume_ul": 30000.0},
        }
        for k, v in defaults.items():
            self.sources.setdefault(k, v)

    def new_plate(self):
        self.plate = {}

    def transfer(self, source: str, well: str, volume_ul: float):
        fault, self.fault_next = self.fault_next, None
        if self.state == "error":
            raise InstrumentError("DeviceInError", "liquid handler in error state; recover first")
        if fault == "tip_missing":
            self.state = "error"
            raise InstrumentError("TipMissing", "no tip detected on channel 1")
        if source not in self.sources:
            raise InstrumentError("UnknownSource", f"unknown source '{source}'")
        if not valid_well(well):
            raise InstrumentError("InvalidParameter", f"bad well '{well}'")
        if not PIPETTE_MIN_UL <= volume_ul <= PIPETTE_MAX_UL:
            raise InstrumentError("VolumeOutOfRange",
                                  f"{volume_ul} uL outside {PIPETTE_MIN_UL}-{PIPETTE_MAX_UL} uL")
        src = self.sources[source]
        if src["volume_ul"] < volume_ul:
            raise InstrumentError("SourceEmpty", f"source '{source}' has {src['volume_ul']} uL")
        wc = self.plate.setdefault(well, WellContent())
        if wc.volume_ul + volume_ul > WELL_MAX_UL:
            raise InstrumentError("WellOverflow",
                                  f"{well}: {wc.volume_ul + volume_ul} uL exceeds {WELL_MAX_UL} uL")
        src["volume_ul"] -= volume_ul
        wc.volume_ul += volume_ul
        wc.protein_ug += src["protein_ug_ml"] * volume_ul / 1000.0
        if src["reagent"]:
            wc.reagent_ul += volume_ul
        self.dispense_count += 1

    def recover(self):
        self.state = "idle"


def plate_to_json(plate: dict[str, WellContent]) -> str:
    import json
    return json.dumps({w: [c.volume_ul, c.protein_ug, c.reagent_ul] for w, c in plate.items()})


def plate_from_json(s: str) -> dict[str, WellContent]:
    import json
    return {w: WellContent(*v) for w, v in json.loads(s).items()}
