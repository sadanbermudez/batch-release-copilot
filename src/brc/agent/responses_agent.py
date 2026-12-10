"""MLflow ResponsesAgent entry point (models-from-code). Logged by databricks/06_register_agent.py (or scripts/log_register_agent.py)."""
import json
import os

import mlflow
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import ResponsesAgentRequest, ResponsesAgentResponse

from brc.agent.agent import default_backend, investigate
from brc.agent.identity import MissingRequester, requester_from_inputs

PUBLIC_KEYS = ("hypotheses", "draft_report", "security_notes", "refusal", "approval", "meta")


def public_result(result: dict, deferred: bool) -> dict:
    """What the endpoint returns: an allow-list (no tool arguments, evidence log, raw model text or queue row).
    In deferred mode nothing was queued, whatever the model said: the App records the request, started by a person."""
    out = {k: result[k] for k in PUBLIC_KEYS if k in result}
    out["guard"] = {"injection_flags": (result.get("guard") or {}).get("injection_flags", [])}
    if deferred:
        out["approval"] = {"status": "NOT_SUBMITTED", "request_id": None, "note": "Only QA can approve."}
    return out


class DeviationAgent(ResponsesAgent):
    def __init__(self):
        self.endpoint = os.environ.get("BRC_LLM_ENDPOINT", "databricks-qwen3-next-80b-a3b-instruct")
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
        result = public_result(result, deferred=getattr(self._backend, "name", "") == "databricks-deferred")
        text = json.dumps(result, ensure_ascii=False, indent=1)
        return ResponsesAgentResponse(
            output=[self.create_text_output_item(text, "msg_1")],  # type: ignore[list-item]
            custom_outputs={"approval": result["approval"], "meta": result.get("meta", {})})


mlflow.models.set_model(DeviationAgent())
