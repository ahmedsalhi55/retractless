"""Connector for providers that accept the OpenAI Chat Completions request format (OpenAI,
DeepSeek, Mistral, Google Gemini's compatibility endpoint, LM Studio, vLLM, ...).

Providers differ in what they accept, so the request steps down until one works and the client
remembers it: an exact JSON schema, then JSON mode with the schema in the prompt (DeepSeek only
offers this), then plain text with the schema in the prompt; ``temperature`` is dropped for
models that reject it. Only HTTP 400/422 answers move to the next step.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from retractless.application.ports import LLMRequest
from retractless.infrastructure.llm.base import LLMResponseError, Usage, parse_json_object


class ProviderError(RuntimeError):
    """The provider rejected the request (bad key, unknown model, quota, ...)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


_VARIANTS = (
    ("schema", True),
    ("json_object", True),
    ("json_object", False),
    ("plain", False),
)


def _schema_instruction(schema: dict[str, Any]) -> str:
    return (
        "\n\nAnswer with one JSON object only (no prose, no code fences), matching this JSON "
        "schema:\n" + json.dumps(schema)
    )


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    error = body.get("error", body) if isinstance(body, dict) else body
    if isinstance(error, dict):
        return str(error.get("message") or error)[:300]
    return str(error)[:300]


class OpenAICompatibleClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 300.0,
        http: httpx.Client | None = None,
        id_prefix: str = "",
    ) -> None:
        self._base = base_url.rstrip("/")
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = http or httpx.Client(timeout=timeout)
        self._prefix = id_prefix
        self._variant = 0
        self.usage = Usage()

    @property
    def model_id(self) -> str:
        return f"{self._prefix}{self._model}"

    def _body(self, request: LLMRequest, variant: int) -> dict[str, Any]:
        mode, temperature = _VARIANTS[variant]
        user = request.user_with_document()
        if mode != "schema":
            user += _schema_instruction(request.json_schema)
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": user},
            ],
        }
        if temperature:
            body["temperature"] = 0
        if mode == "schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "verdict", "schema": request.json_schema, "strict": True},
            }
        elif mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        while True:
            response = self._http.post(
                f"{self._base}/chat/completions",
                json=self._body(request, self._variant),
                headers=self._headers,
            )
            if response.status_code in (400, 422) and self._variant + 1 < len(_VARIANTS):
                self._variant += 1  # this provider or model does not accept that request form
                continue
            if response.status_code >= 400:
                raise ProviderError(response.status_code, _error_text(response))
            break
        payload = response.json()
        self._add_usage(payload.get("usage") or {})
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseError("unexpected response shape") from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMResponseError("empty answer")
        return parse_json_object(_strip_fences(text))

    def _add_usage(self, usage: dict[str, Any]) -> None:
        prompt = int(usage.get("prompt_tokens") or 0)
        details = usage.get("prompt_tokens_details") or {}
        cached = int(details.get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0)
        self.usage.requests += 1
        self.usage.input_tokens += max(prompt - cached, 0)
        self.usage.cache_read_tokens += cached
        self.usage.output_tokens += int(usage.get("completion_tokens") or 0)

    def list_models(self) -> list[str]:
        response = self._http.get(f"{self._base}/models", headers=self._headers)
        if response.status_code >= 400:
            raise ProviderError(response.status_code, _error_text(response))
        data = response.json().get("data", [])
        return sorted(str(item["id"]) for item in data if isinstance(item, dict) and "id" in item)


def _strip_fences(text: str) -> str:
    """Some models wrap JSON in a markdown code fence even when told not to."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        stripped = stripped.rsplit("```", 1)[0]
    return stripped.strip()
