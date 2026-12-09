"""Train the PLS soft sensor + drift monitor INSIDE Snowflake and register it.

Run as BRC_ROLE:  python snowflake/train.py

What happens:
  1. src/brc is zipped and uploaded to @BRC.ML.CODE (the same package B1 ships as a wheel).
  2. Stored procedure BRC.ML.TRAIN_TABLET_ASSAY is registered (Python 3.11, Snowflake packages).
  3. The procedure reads CURATED.TABLET_DATASET (calibrate, instrument 1 only), picks components and
     filter by 5-fold CV exactly like B1, fits the DriftMonitor, wraps both into one CustomModel
     that returns prediction + T2 + Q + flags, and logs it to the Model Registry as
     BRC.ML.TABLET_ASSAY_PLS, version given by the caller.
Training happens in the warehouse, so the pickled model and the scoring runtime have the same
library versions by construction.
"""

import shutil
import sys
import tempfile
from pathlib import Path

from conn import session
from snowflake.snowpark import Session
from snowflake.snowpark.types import StringType

ROOT = Path(__file__).resolve().parents[1]
N_POINTS = 650


# No `from __future__ import annotations`: Snowpark reads these type hints.
def train_handler(session: Session, version_name: str) -> str:
    import json
    import os
    import tempfile as tf

    import numpy as np
    import pandas as pd
    from snowflake.ml.model import custom_model, model_signature
    from snowflake.ml.registry import Registry

    from brc.drift import DriftMonitor
    from brc.model import fit_cv

    pdf = (
        session.table("CURATED.TABLET_DATASET")
        .filter("split = 'calibrate' AND instrument = 1")
        .to_pandas()
        .sort_values("TABLET_ID")
    )
    X = np.vstack(pdf["SPECTRUM"].map(lambda s: np.asarray(json.loads(s), dtype=float)))
    y = pdf["ASSAY"].to_numpy(dtype=float)

    gs = fit_cv(X, y)
    pipe = gs.best_estimator_
    sg = pipe.named_steps["sg"]
    monitor = DriftMonitor(n_components=5, window=sg.window, deriv=sg.deriv).fit(X)

    workdir = tf.mkdtemp()
    # brc is imported from a zip on the stage; the registry needs a real directory to copy.
    import zipfile

    import brc

    zpath = brc.__file__.split(".zip")[0] + ".zip"
    code_root = os.path.join(workdir, "code")
    zipfile.ZipFile(zpath).extractall(code_root)
    code_dir = os.path.join(code_root, "brc")
    mon_path = os.path.join(workdir, "drift_monitor.json")
    with open(mon_path, "w") as f:
        f.write(monitor.to_json())

    class TabletAssay(custom_model.CustomModel):
        def __init__(self, context: custom_model.ModelContext) -> None:
            super().__init__(context)
            self.pipe = context.model_ref("pipe")
            from brc.drift import DriftMonitor as DM

            with open(context.path("monitor")) as fh:
                self.monitor = DM.from_json(fh.read())

        @custom_model.inference_api
        def predict(self, X: pd.DataFrame) -> pd.DataFrame:
            S = np.vstack(X["SPECTRUM"].map(lambda a: np.asarray(a, dtype=float)))
            yhat = np.asarray(self.pipe.predict(S)).ravel()
            t2, q, f_t2_99, f_q_99 = self.monitor.flags(S, 99)
            _, _, f_t2_95, f_q_95 = self.monitor.flags(S, 95)
            return pd.DataFrame(
                {
                    "ASSAY_PRED": yhat,
                    "T2": t2,
                    "Q": q,
                    "T2_FLAG_95": f_t2_95,
                    "Q_FLAG_95": f_q_95,
                    "T2_FLAG_99": f_t2_99,
                    "Q_FLAG_99": f_q_99,
                }
            )

    FS = model_signature.FeatureSpec
    DT = model_signature.DataType
    sig = model_signature.ModelSignature(
        inputs=[FS("SPECTRUM", DT.DOUBLE, shape=(X.shape[1],))],
        outputs=[FS("ASSAY_PRED", DT.DOUBLE), FS("T2", DT.DOUBLE), FS("Q", DT.DOUBLE)]
        + [FS(n, DT.BOOL) for n in ("T2_FLAG_95", "Q_FLAG_95", "T2_FLAG_99", "Q_FLAG_99")],
    )
    ctx = custom_model.ModelContext(models={"pipe": pipe}, artifacts={"monitor": mon_path})
    reg = Registry(session=session, database_name="BRC", schema_name="ML")
    mv = reg.log_model(
        TabletAssay(ctx),
        model_name="TABLET_ASSAY_PLS",
        version_name=version_name,
        signatures={"predict": sig},
        sample_input_data=pd.DataFrame({"SPECTRUM": [list(X[0])]}),
        conda_dependencies=["scikit-learn", "scipy", "numpy", "pandas"],
        code_paths=[code_dir],
        comment="PLS assay soft sensor + T2/Q drift monitor (B3a)",
        options={"relax_version": True},
    )
    mv.set_metric("cv_rmse", float(-gs.best_score_))
    mv.set_metric("n_components", int(gs.best_params_["pls__n_components"]))
    reg.get_model("TABLET_ASSAY_PLS").default = version_name
    import sklearn

    return json.dumps(
        {
            "best_params": {k: int(v) for k, v in gs.best_params_.items()},
            "cv_rmse": float(-gs.best_score_),
            "limits": monitor.limits_,
            "n_cal": int(len(y)),
            "sklearn": sklearn.__version__,
            "numpy": np.__version__,
        }
    )


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else "V1"
    s = session(role="BRC_ROLE", warehouse="BRC_WH", database="BRC", schema="ML")
    s.sql("CREATE STAGE IF NOT EXISTS ML.CODE").collect()
    tmp = Path(tempfile.mkdtemp())
    zip_path = shutil.make_archive(str(tmp / "brc"), "zip", ROOT / "src")
    s.file.put(zip_path, "@ML.CODE", auto_compress=False, overwrite=True)
    s.sproc.register(
        train_handler,
        name="ML.TRAIN_TABLET_ASSAY",
        return_type=StringType(),
        input_types=[StringType()],
        packages=[
            "snowflake-snowpark-python",
            "snowflake-ml-python==2.11.0",
            "scikit-learn",
            "scipy",
            "numpy",
            "pandas",
        ],
        imports=["@ML.CODE/brc.zip"],
        replace=True,
        execute_as="caller",
    )
    print(s.sql(f"CALL ML.TRAIN_TABLET_ASSAY('{version}')").collect()[0][0])
