"""Streamlit in Snowflake: predictions and drift flags for the assay soft sensor."""

import streamlit as st
from snowflake.snowpark.context import get_active_session

session = get_active_session()
st.title("Tablet assay soft sensor: predictions and drift")
df = session.table("CURATED.PREDICTIONS").to_pandas()
df["INSTRUMENT"] = df["INSTRUMENT"].astype(str)

summary = (
    df.assign(ERR2=(df.ASSAY_PRED - df.ASSAY_REF) ** 2)
    .groupby("INSTRUMENT")
    .agg(
        n=("TABLET_ID", "count"),
        rmsep=("ERR2", lambda s: s.mean() ** 0.5),
        drift_flag_rate=("DRIFT_FLAG_99", "mean"),
    )
    .round(3)
)
st.subheader("Test split by instrument (instrument 2 has no calibration transfer)")
st.dataframe(summary)
st.subheader("Predicted vs reference assay")
st.scatter_chart(df, x="ASSAY_REF", y="ASSAY_PRED", color="INSTRUMENT")
st.subheader("Q residual by instrument (flag at 99% limit shown in table)")
st.bar_chart(df.groupby("INSTRUMENT")["Q"].median())
st.subheader("Flagged tablets")
st.dataframe(df[df.DRIFT_FLAG_99][["TABLET_ID", "INSTRUMENT", "ASSAY_PRED", "T2", "Q"]].head(200))
