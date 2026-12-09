"""LLM access: Databricks foundation-model endpoint through its OpenAI-compatible API."""
from __future__ import annotations

import os
from typing import Protocol

DEFAULT_MODEL = "databricks-meta-llama-3-3-70b-instruct"


class LLM(Protocol):
    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        """Return an assistant message dict: {content, tool_calls:[{id,name,arguments(json str)}]}."""


class DatabricksLLM:
    def __init__(self, model: str = DEFAULT_MODEL, profile: str = "brc", temperature: float = 0.0):
        cli_dir = "<home>/tools/databricks-cli"
        if os.path.isdir(cli_dir) and cli_dir not in os.environ.get("PATH", ""):
            os.environ["PATH"] = cli_dir + os.pathsep + os.environ.get("PATH", "")
        from databricks.sdk import WorkspaceClient
        self.client = WorkspaceClient(profile=profile).serving_endpoints.get_open_ai_client()
        self.model, self.temperature = model, temperature
        self.calls = 0

    def chat(self, messages, tools):
        self.calls += 1
        r = self.client.chat.completions.create(model=self.model, messages=messages, tools=tools,
                                                temperature=self.temperature, max_tokens=1500, timeout=60)
        m = r.choices[0].message
        return {"content": m.content or "",
                "tool_calls": [{"id": t.id, "name": t.function.name, "arguments": t.function.arguments}
                               for t in (m.tool_calls or [])]}
