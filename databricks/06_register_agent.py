# Databricks notebook source
"""Log the ResponsesAgent and register it in Unity Catalog (runs on Linux serverless).

Sets alias `challenger` only. scripts/promote.py moves challenger -> champion when the eval gate passes.

Logging from a Windows laptop stores an absolute Windows path for the models-from-code file and the serving
container cannot load it (seen on 2026-12-09, model versions 1 and 2). Logging here avoids that.
"""


dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "brc")
dbutils.widgets.text("endpoint", "databricks-qwen3-next-80b-a3b-instruct")
dbutils.widgets.text("alias", "challenger")
dbutils.widgets.text("warehouse_id", "")
dbutils.widgets.text("injection_classifier", "databricks-meta-llama-3-3-70b-instruct")
dbutils.widgets.text("experiment", "/Shared/b2-deviation-agent")


class a:  # noqa: N801
    catalog = dbutils.widgets.get("catalog")
    schema = dbutils.widgets.get("schema")
    endpoint = dbutils.widgets.get("endpoint")
    alias = dbutils.widgets.get("alias")
    warehouse = dbutils.widgets.get("warehouse_id")
    experiment = dbutils.widgets.get("experiment")
    warehouse_id = dbutils.widgets.get("warehouse_id")
    classifier = dbutils.widgets.get("injection_classifier")


import os

import mlflow
from mlflow.models.resources import (
    DatabricksServingEndpoint,
    DatabricksSQLWarehouse,
    DatabricksTable,
    DatabricksVectorSearchIndex,
)

import brc
import brc.agent
from brc.agent.agent import PROMPT_VERSION
from brc.agent.injection_guard import PROMPT_VERSION as INJ_VERSION

pkg = os.path.dirname(brc.agent.__file__)
model_file = os.path.join(pkg, "responses_agent.py")
name = f"{a.catalog}.{a.schema}.deviation_agent"
fq = f"{a.catalog}.{a.schema}"
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(a.experiment)
os.environ["BRC_LLM_ENDPOINT"] = a.endpoint
os.environ["BRC_WAREHOUSE_ID"] = a.warehouse
with mlflow.start_run(run_name="log-agent-linux"):
    mlflow.log_params({"llm_endpoint": a.endpoint, "prompt_version": PROMPT_VERSION, "brc_version": brc.__version__
                       if hasattr(brc, "__version__") else "", "injection_classifier": a.classifier,
                       "injection_prompt": INJ_VERSION})
    info = mlflow.pyfunc.log_model(
        name="agent", python_model=model_file, code_paths=[os.path.dirname(pkg)],
        pip_requirements=["mlflow==3.18.1", "openai", "httpx", "databricks-sdk", "numpy", "pandas", "scipy", "scikit-learn"],
        input_example={"input": [{"role": "user", "content": "Batch B26-0128: NIR assay alarm on Line 1."}]},
        resources=[DatabricksServingEndpoint(a.endpoint), DatabricksServingEndpoint(a.classifier), DatabricksVectorSearchIndex(f"{fq}.kb_chunks_index"),
                   DatabricksSQLWarehouse(a.warehouse_id), DatabricksTable(f"{fq}.batch_records"),
                   DatabricksTable(f"{fq}.gold_predictions"), DatabricksTable(f"{fq}.approval_requests")],
        registered_model_name=name)
v = info.registered_model_version
c = mlflow.MlflowClient()
c.set_registered_model_alias(name, a.alias, v)
for k, val in {"prompt_version": PROMPT_VERSION, "llm_endpoint": a.endpoint, "injection_classifier": a.classifier}.items():
    c.set_model_version_tag(name, v, k, val)
print("registered", name, "version", v, "alias", a.alias)
