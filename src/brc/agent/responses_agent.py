"""MLflow ResponsesAgent entry point (models-from-code). Logged by databricks/05_log_register_agent.py."""
import json
import os

import mlflow
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import ResponsesAgentRequest, ResponsesAgentResponse

from brc.agent.agent import default_backend, investigate
from brc.agent.identity import MissingRequester, requester_from_inputs


class DeviationAgent(ResponsesAgent):
    def __init__(self):
        self.endpoint = os.environ.get("BRC_LLM_ENDPOINT", "databricks-gpt-oss-120b")
        self._backend = None
        self._client = None  # tests inject a fake chat client

    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:  # type: ignore[override]
        if self._backend is None:
            self._backend = default_backend()
        user = ""
        for m in request.input:
            if getattr(m, "role", "user") == "user":
                c = m.content  # type: ignore[union-attr]
                user = c if isinstance(c, str) else "".join(getattr(p, "text", "") for p in c)
        try:
            who = requester_from_inputs(getattr(request, "custom_inputs", None))
        except MissingRequester as e:
            refusal = {"hypotheses": [], "refusal": str(e), "approval": {"status": "NOT_SUBMITTED", "request_id": None},
                       "meta": {}}
            return ResponsesAgentResponse(
                output=[self.create_text_output_item(json.dumps(refusal), "msg_1")],  # type: ignore[list-item]
                custom_outputs={"approval": refusal["approval"], "meta": {}})
        result = investigate(user, self._backend, self.endpoint, client=self._client, requested_by=who)
        pending = getattr(self._backend, "pending", None)
        if pending:  # deferred mode: the App records the row, with the signed-in user as requester
            result["queue_row"] = pending[-1]
        text = json.dumps(result, ensure_ascii=False, indent=1)
        return ResponsesAgentResponse(
            output=[self.create_text_output_item(text, "msg_1")],  # type: ignore[list-item]
            custom_outputs={"approval": result["approval"], "meta": result["meta"]})


mlflow.models.set_model(DeviationAgent())
