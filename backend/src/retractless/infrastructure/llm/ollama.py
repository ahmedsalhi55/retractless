"""Connector for Ollama's own API (``/api/chat``), used for local models.

Ollama's own API is used instead of its OpenAI-compatible one because it lets the request set the
context window (``options.num_ctx``): a whole release can be 20,000 tokens, and a smaller window
would silently drop most of it. Structured output uses ``format`` with the JSON schema.
"""

from __future__ import annotations

from typing import Any

import httpx

from retractless.application.ports import LLMRequest
from retractless.infrastructure.llm.base import LLMResponseError, Usage, parse_json_object
from retractless.infrastructure.llm.openai_compatible import ProviderError

DEFAULT_URL = "http://localhost:11434"
MIN_CONTEXT = 8_192
MAX_CONTEXT = 131_072
OUTPUT_ROOM = 2_048  # tokens kept free for the answer
CHARS_PER_TOKEN = 3  # conservative: real text averages closer to 4


def context_window(request: LLMRequest) -> int:
    """Enough room for the whole prompt plus the answer, in steps of 1,024 tokens."""
    chars = len(request.system) + len(request.user_with_document())
    needed = chars // CHARS_PER_TOKEN + OUTPUT_ROOM
    rounded = -(-needed // 1024) * 1024
    return max(MIN_CONTEXT, min(MAX_CONTEXT, rounded))


class OllamaClient:
    def __init__(
        self,
        model: str,
        base_url: str = DEFAULT_URL,
        timeout: float = 600.0,
        http: httpx.Client | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._model = model
        self._http = http or httpx.Client(timeout=timeout)
        self.usage = Usage()

    @property
    def model_id(self) -> str:
        return f"ollama:{self._model}"

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        body = {
            "model": self._model,
            "stream": False,
            "format": request.json_schema,
            "options": {"temperature": 0, "num_ctx": context_window(request)},
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user_with_document()},
            ],
        }
        response = self._http.post(f"{self._base}/api/chat", json=body)
        if response.status_code >= 400:
            raise ProviderError(response.status_code, response.text[:300])
        payload = response.json()
        self.usage.requests += 1
        self.usage.input_tokens += int(payload.get("prompt_eval_count") or 0)
        self.usage.output_tokens += int(payload.get("eval_count") or 0)
        try:
            text = payload["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMResponseError("unexpected response shape") from exc
        return parse_json_object(str(text))

    def list_models(self) -> list[str]:
        response = self._http.get(f"{self._base}/api/tags")
        if response.status_code >= 400:
            raise ProviderError(response.status_code, response.text[:300])
        models = response.json().get("models", [])
        return sorted(
            str(m["name"]) for m in models if isinstance(m, dict) and "name" in m and _local(m)
        )


def _local(model: dict[str, Any]) -> bool:
    """Ollama can also list cloud models that run on Ollama's servers; drafts must not go there
    by mistake, so only models with weights on this machine are offered."""
    name = str(model.get("name", ""))
    return bool(model.get("size")) and not model.get("remote_host") and "cloud" not in name
