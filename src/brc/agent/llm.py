"""Thin chat client for Databricks Foundation Model endpoints (OpenAI-compatible)."""
from __future__ import annotations

import os
import time

import mlflow

# USD per 1M tokens (input, output). Databricks pay-per-token list prices; see docs/b2 for provenance.
PRICES = {
    "databricks-meta-llama-3-3-70b-instruct": (0.50, 1.50),
    "databricks-gpt-oss-120b": (0.15, 0.60),
    "databricks-gpt-oss-20b": (0.07, 0.30),
    "databricks-llama-4-maverick": (0.50, 1.50),
    "databricks-qwen3-next-80b-a3b-instruct": (0.15, 1.20),
}


def make_client():
    from databricks.sdk import WorkspaceClient
    prof = os.environ.get("BRC_PROFILE")
    w = WorkspaceClient(profile=prof) if prof else WorkspaceClient()
    return w.serving_endpoints.get_open_ai_client().with_options(timeout=120.0, max_retries=0)


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


class Chat:
    def __init__(self, endpoint: str, client=None, max_tokens: int = 3500):
        self.endpoint, self.client, self.max_tokens = endpoint, client or make_client(), max_tokens
        self.in_tokens = self.out_tokens = 0
        self.llm_seconds = 0.0
        self.calls = 0
        self.retries = 0

    RETRY_MARKERS = ("429", "500", "502", "503", "504", "timeout", "Timeout", "REQUEST_LIMIT", "rate limit",
                     "RateLimit", "temporarily unavailable", "Connection")

    def __call__(self, messages, tools=None, attempts: int = 7):
        """One chat completion. Retries rate limits and transient errors with exponential backoff and jitter
        (2, 4, 8, 16, 32, 60 s, plus up to 30%), so a 429 storm does not become a failed case."""
        import random
        last = None
        for attempt in range(attempts):
            try:
                t0 = time.time()
                with mlflow.start_span(name="llm", span_type="CHAT_MODEL") as sp:
                    sp.set_inputs({"endpoint": self.endpoint, "n_messages": len(messages)})
                    kw = dict(model=self.endpoint, messages=messages, temperature=0.0, max_tokens=self.max_tokens)
                    if tools:
                        kw["tools"] = tools
                    r = self.client.chat.completions.create(**kw)
                    u = r.usage
                    sp.set_outputs({"usage": {"in": u.prompt_tokens, "out": u.completion_tokens}})
                dt_ = time.time() - t0
                self.llm_seconds += dt_
                self.calls += 1
                self.in_tokens += u.prompt_tokens or 0
                self.out_tokens += u.completion_tokens or 0
                return r.choices[0].message
            except Exception as e:  # noqa: BLE001
                last = e
                msg = f"{type(e).__name__}: {e}"
                if attempt < attempts - 1 and any(s in msg for s in self.RETRY_MARKERS):
                    self.retries += 1
                    wait = min(60.0, 2.0 ** (attempt + 1))
                    time.sleep(wait * (1 + 0.3 * random.random()))  # noqa: S311 - jitter, not security
                    continue
                raise
        raise last  # type: ignore[misc]

    def cost_usd(self) -> float | None:
        p = PRICES.get(self.endpoint)
        if not p:
            return None
        return (self.in_tokens * p[0] + self.out_tokens * p[1]) / 1e6
