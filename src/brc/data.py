"""Load the IDRC 2002 pharmaceutical tablet shootout .mat file into a tidy table.

Source: https://eigenvector.com/resources/data-sets/nir-spectra-of-pharmaceutical-tablets-from-shootout/
No licence is stated by the source, so the data is never committed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import scipy.io

SPLITS = ("calibrate", "validate", "test")
INSTRUMENTS = (1, 2)
TARGETS = ("weight", "hardness", "assay")
DEFAULT_PATH = Path("data/raw/shootout/nir_shootout_2002.mat")


def load_tidy(path: str | Path = DEFAULT_PATH) -> pd.DataFrame:
    """One row per tablet per instrument.

    Columns: tablet_id, instrument, split, wavelengths (array), spectrum (array),
    weight, hardness, assay. Row i of ``<split>_1`` and ``<split>_2`` is the same tablet.
    """
    m = scipy.io.loadmat(str(path), squeeze_me=True, struct_as_record=False)
    rows = []
    for split in SPLITS:
        y = np.asarray(m[f"{split}_Y"].data, dtype=float)
        for inst in INSTRUMENTS:
            block = m[f"{split}_{inst}"]
            x = np.asarray(block.data, dtype=float)
            wl = np.asarray(block.axisscale[1, 0], dtype=float)
            if x.shape[0] != y.shape[0] or x.shape[1] != wl.shape[0]:
                raise ValueError(f"shape mismatch in {split}_{inst}")
            for i in range(x.shape[0]):
                rows.append(
                    {
                        "tablet_id": f"{split}_{i:03d}",
                        "instrument": inst,
                        "split": split,
                        "wavelengths": wl,
                        "spectrum": x[i],
                        **{t: y[i, k] for k, t in enumerate(TARGETS)},
                    }
                )
    return pd.DataFrame(rows)


def to_parquet(df: pd.DataFrame, path: str | Path) -> None:
    out = df.copy()
    out["wavelengths"] = out["wavelengths"].map(list)
    out["spectrum"] = out["spectrum"].map(list)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, index=False)


def select(df: pd.DataFrame, split: str, instrument: int):
    """Return X (n x p), Y dataframe of targets, and tablet ids, ordered by tablet_id."""
    sub = df[(df.split == split) & (df.instrument == instrument)].sort_values("tablet_id")
    x = np.vstack(sub["spectrum"].to_numpy())
    return x, sub[list(TARGETS)].reset_index(drop=True), sub["tablet_id"].to_numpy()
