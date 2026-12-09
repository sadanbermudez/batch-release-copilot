-- Curated layer (run as BRC_ROLE, python snowflake/run_sql.py snowflake/curated.sql; runs as BRC_ROLE)

-- QC view: drop any spectrum that is the wrong length or has a missing value.
CREATE OR REPLACE VIEW CURATED.SPECTRA_QC AS
SELECT s.*
FROM RAW.SPECTRA s
WHERE ARRAY_SIZE(s.spectrum) = (SELECT COUNT(*) FROM RAW.WAVELENGTHS)
  AND ARRAY_SIZE(ARRAY_COMPACT(s.spectrum)) = ARRAY_SIZE(s.spectrum);

-- Spectrum + reference values, one row per tablet per instrument. Dynamic table so it follows RAW.
CREATE OR REPLACE DYNAMIC TABLE CURATED.TABLET_DATASET
  TARGET_LAG = '1 day' WAREHOUSE = BRC_WH
AS
SELECT q.tablet_id, q.instrument, q.split, q.spectrum, r.weight, r.hardness, r.assay
FROM CURATED.SPECTRA_QC q
JOIN RAW.REFERENCE r USING (tablet_id);
