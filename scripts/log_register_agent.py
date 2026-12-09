"""Log the ResponsesAgent to MLflow, register it in UC as workspace.brc.deviation_agent, set alias challenger.
Usage: python scripts/log_register_agent.py [--endpoint databricks-qwen3-next-80b-a3b-instruct]
Prefer the bundle job b2-register-agent (logs from Linux; a Windows-logged model could not load in serving).
Promotion to champion is scripts/promote.py, behind the eval gate.
"""
import argparse
import os
import sys
from pathlib import Path

pass
ROOT = Path(__file__).resolve().parents[1]
if os.environ.get("DATABRICKS_CLI_DIR"):  # optional: directory that holds the databricks CLI
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(ROOT / "src"))

import mlflow  # noqa: E402
from mlflow.models.resources import (  # noqa: E402
    DatabricksServingEndpoint,
    DatabricksSQLWarehouse,
    DatabricksTable,
    DatabricksVectorSearchIndex,
)

ap = argparse.ArgumentParser()
ap.add_argument("--endpoint", default="databricks-qwen3-next-80b-a3b-instruct")
ap.add_argument("--alias", default="challenger")
ap.add_argument("--warehouse-id", default=os.environ.get("BRC_WAREHOUSE_ID", ""))
a = ap.parse_args()
name = "workspace.brc.deviation_agent"
mlflow.set_tracking_uri("databricks")
mlflow.set_registry_uri("databricks-uc")
from brc.agent.agent import PROMPT_VERSION  # noqa: E402

mlflow.set_experiment(os.environ.get("BRC_MLFLOW_EXPERIMENT", "/Shared/b2-deviation-agent"))
os.environ["BRC_LLM_ENDPOINT"] = a.endpoint
os.chdir(ROOT / "src" / "brc" / "agent")  # so the model stores a relative path
with mlflow.start_run(run_name="log-agent"):
    mlflow.log_params({"llm_endpoint": a.endpoint, "prompt_version": PROMPT_VERSION})
    info = mlflow.pyfunc.log_model(
        name="agent", python_model="responses_agent.py",  # bare file name: an absolute Windows path breaks loading in serving
        code_paths=[str(ROOT / "src" / "brc")],
        pip_requirements=["mlflow==3.18.1", "openai", "httpx", "databricks-sdk", "numpy", "pandas", "scipy", "scikit-learn"],
        input_example={"input": [{"role": "user", "content": "Batch B26-0128: NIR assay alarm on Line 1."}]},
        resources=[DatabricksServingEndpoint(a.endpoint), DatabricksVectorSearchIndex("workspace.brc.kb_chunks_index"),
                   DatabricksSQLWarehouse(a.warehouse_id), DatabricksTable("workspace.brc.batch_records"),
                   DatabricksTable("workspace.brc.gold_predictions"), DatabricksTable("workspace.brc.approval_requests")],
        registered_model_name=name)
    v = info.registered_model_version
c = mlflow.MlflowClient()
c.set_registered_model_alias(name, a.alias, v)
print("registered", name, "version", v, "alias", a.alias, "model_uri", info.model_uri)
