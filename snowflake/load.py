"""Load the shootout data into BRC.RAW (run as BRC_ROLE).

Design: one row per spectrum, spectrum stored as ARRAY of 650 doubles, wavelength axis stored once.
Why ARRAY and not 650 columns: the table stays 5 columns wide, the array goes straight into
Python (sproc, UDF, model) as a list with no pivoting, and a different spectrometer with another
number of points needs no schema change. Cost: SQL cannot filter on one wavelength without
indexing into the array (spectrum[100]); a curated view can expose single bands when needed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from conn import session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.data import load_tidy  # noqa: E402

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/shootout/nir_shootout_2002.mat")

df = load_tidy(DATA)
wl = np.vstack(df["wavelengths"].to_numpy())
assert (wl == wl[0]).all(), "wavelength axes differ between blocks"

s = session(role="BRC_ROLE", warehouse="BRC_WH", database="BRC", schema="RAW")
s.sql("""CREATE OR REPLACE TABLE RAW.WAVELENGTHS (idx NUMBER(4,0), nm FLOAT)""").collect()
s.sql("""CREATE OR REPLACE TABLE RAW.SPECTRA (
  tablet_id VARCHAR, instrument NUMBER(1,0), split VARCHAR, spectrum ARRAY,
  loaded_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP())""").collect()
s.sql("""CREATE OR REPLACE TABLE RAW.REFERENCE (
  tablet_id VARCHAR, split VARCHAR, weight FLOAT, hardness FLOAT, assay FLOAT)""").collect()

s.create_dataframe(pd.DataFrame({"IDX": range(wl.shape[1]), "NM": wl[0]})).write.mode(
    "append"
).save_as_table("RAW.WAVELENGTHS")

stg = pd.DataFrame(
    {
        "TABLET_ID": df.tablet_id,
        "INSTRUMENT": df.instrument,
        "SPLIT": df.split,
        "SPECTRUM_JSON": df.spectrum.map(lambda a: json.dumps([float(v) for v in a])),
    }
)
s.create_dataframe(stg).write.mode("overwrite").save_as_table(
    "RAW.STG_SPECTRA", table_type="temporary"
)
s.sql("""INSERT INTO RAW.SPECTRA (tablet_id, instrument, split, spectrum)
         SELECT TABLET_ID, INSTRUMENT, SPLIT, PARSE_JSON(SPECTRUM_JSON)::ARRAY 
         FROM RAW.STG_SPECTRA""").collect()

ref = df[df.instrument == 1][["tablet_id", "split", "weight", "hardness", "assay"]].rename(
    columns=str.upper
)
s.create_dataframe(ref).write.mode("append").save_as_table("RAW.REFERENCE")

for t in ("WAVELENGTHS", "SPECTRA", "REFERENCE"):
    print(t, s.table(f"RAW.{t}").count())
