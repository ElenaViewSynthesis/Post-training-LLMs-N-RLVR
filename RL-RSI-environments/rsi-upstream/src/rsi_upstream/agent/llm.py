"""Minimal OpenAI-compatible chat client (vLLM `vllm serve`, SGLang `--enable-openai`), stdlib only."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ChatResult:
    text: str
    usage: dict[str, Any] = field(default_factory=dict)
    finish_reason: str | None = None
    raw: dict[str, Any] | None = None


class ChatClient:
    """POST {base_url}/chat/completions. Extra sampling keys (top_k, min_p, repetition_penalty,
    chat_template_kwargs) are passed through; vLLM and SGLang both accept them as top-level fields."""

    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: int = 600,
                 retries: int = 4, default_sampling: dict[str, Any] | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get("RSI_LLM_API_KEY", "EMPTY")
        self.timeout, self.retries = timeout, retries
        self.default_sampling = default_sampling or {}
        self.usage_log: list[dict[str, Any]] = []

    def chat(self, messages: list[dict[str, Any]], **sampling: Any) -> ChatResult:
        body = {"model": self.model, "messages": messages, **self.default_sampling, **sampling}
        data = json.dumps(body).encode()
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(f"{self.base_url}/chat/completions", data=data, method="POST",
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {self.api_key}"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    out = json.loads(r.read())
                choice = out["choices"][0]
                usage = out.get("usage") or {}
                self.usage_log.append({"model": self.model, **usage})
                return ChatResult(choice["message"].get("content") or "", usage, choice.get("finish_reason"), out)
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as e:
                last = e
                if isinstance(e, urllib.error.HTTPError) and e.code in (400, 401, 403, 404, 422):
                    raise RuntimeError(f"{e.code} from {self.base_url}: {e.read()[:500]!r}") from e
                time.sleep(min(30, 2 ** attempt))
        raise RuntimeError(f"chat failed after {self.retries + 1} attempts: {last}")


class ScriptedClient:
    """Deterministic stand-in for tests and pipeline smoke runs. Exports refuse its trajectories
    unless explicitly allowed, because scripted demonstrations are not policy samples."""

    def __init__(self, script: list[str] | Callable[[list[dict[str, Any]]], str], model: str = "scripted") -> None:
        self.script = script
        self.model = model
        self._i = 0
        self.usage_log: list[dict[str, Any]] = []

    def chat(self, messages: list[dict[str, Any]], **sampling: Any) -> ChatResult:
        if callable(self.script):
            return ChatResult(self.script(messages))
        text = self.script[min(self._i, len(self.script) - 1)]
        self._i += 1
        return ChatResult(text)
