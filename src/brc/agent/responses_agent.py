"""MLflow ResponsesAgent entry point (models-from-code). Logged by databricks/05_log_register_agent.py."""
import json
import os

import mlflow
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import ResponsesAgentRequest, ResponsesAgentResponse

from brc.agent.agent import default_backend, investigate


class DeviationAgent(ResponsesAgent):
    def __init__(self):
        self.endpoint = os.environ.get("BRC_LLM_ENDPOINT", "databricks-gpt-oss-120b")
        self._backend = None

    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:  # type: ignore[override]
        if self._backend is None:
            self._backend = default_backend()
        user = ""
        for m in request.input:
            if getattr(m, "role", "user") == "user":
                c = m.content  # type: ignore[union-attr]
                user = c if isinstance(c, str) else "".join(getattr(p, "text", "") for p in c)
        result = investigate(user, self._backend, self.endpoint)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        return ResponsesAgentResponse(
            output=[self.create_text_output_item(text, "msg_1")],  # type: ignore[list-item]
            custom_outputs={"approval": result["approval"], "meta": result["meta"]})


mlflow.models.set_model(DeviationAgent())
