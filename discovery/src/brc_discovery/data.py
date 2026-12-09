"""Dataset loading (TDC Develop) with label-definition notes.

Licences: TAP (Raybould et al. 2019, PNAS) - CC BY 4.0 via TDC; SAbDab-Chen
(Chen et al. 2020, Bioinformatics; built from SAbDab) - see TDC page before redistribution.
The TDC loader's own download hung here, so the two files were fetched from the same
Harvard Dataverse ids TDC uses (4167113 TAP, 4167164 SAbDab_Chen) into data/tdc/ and
then read through the TDC API (no re-download when the file exists).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "tdc"
TAP_LABELS = ["CDR_Length", "PSH", "PPC", "PNC", "SFvCSP"]


def _fix(d: pd.DataFrame) -> pd.DataFrame:
    d = d.rename(columns={"Antibody_ID": "id", "Antibody": "antibody", "Y": "y"})
    if isinstance(d["antibody"].iloc[0], str):  # TDC stores a stringified [heavy, light] pair
        import re

        d["antibody"] = d["antibody"].map(lambda s: re.findall(r"[ACDEFGHIKLMNPQRSTVWYX]{20,}", s))
        if not d["antibody"].map(len).eq(2).all():
            raise ValueError("expected exactly one heavy and one light chain per antibody")
    d["heavy"] = d["antibody"].map(lambda a: a[0])
    d["light"] = d["antibody"].map(lambda a: a[1])
    return d.drop(columns=["antibody"]).reset_index(drop=True)


def load_tap(label: str) -> pd.DataFrame:
    from tdc.single_pred import Develop

    return _fix(Develop(name="TAP", label_name=label, path=str(DATA_DIR)).get_data())


def load_sabdab_chen() -> pd.DataFrame:
    from tdc.single_pred import Develop

    return _fix(Develop(name="SAbDab_Chen", path=str(DATA_DIR)).get_data())
