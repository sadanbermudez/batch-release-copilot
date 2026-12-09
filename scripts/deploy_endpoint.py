"""Create or update the serving endpoint brc-deviation-agent (scale to zero) for the champion model version."""
import os
import sys

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput

version = sys.argv[1] if len(sys.argv) > 1 else "1"
w = WorkspaceClient(profile=os.environ.get("BRC_PROFILE")) if os.environ.get("BRC_PROFILE") else WorkspaceClient()
cfg = EndpointCoreConfigInput(name="brc-deviation-agent", served_entities=[ServedEntityInput(
    entity_name="workspace.brc.deviation_agent", entity_version=version, workload_size="Small",
    scale_to_zero_enabled=True,
    environment_vars={"BRC_LLM_ENDPOINT": "databricks-qwen3-next-80b-a3b-instruct",
                      "BRC_WAREHOUSE_ID": os.environ["BRC_WAREHOUSE_ID"], "BRC_DEFER_QUEUE": "1", "BRC_CATALOG": "workspace", "BRC_SCHEMA": "brc"})])
names = [e.name for e in w.serving_endpoints.list()]
if "brc-deviation-agent" in names:
    w.serving_endpoints.update_config(name="brc-deviation-agent", served_entities=cfg.served_entities)
else:
    w.serving_endpoints.create(name="brc-deviation-agent", config=cfg)
print("requested endpoint brc-deviation-agent version", version)
