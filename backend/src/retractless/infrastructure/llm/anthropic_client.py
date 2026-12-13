"""Anthropic (Claude) adapter for the ``LLMClient`` port, using the official SDK.

- Structured JSON output via ``output_config.format`` (json_schema).
- ``output_config.effort`` is set explicitly (default ``high`` for these judgment checks).
- Server-side refusal fallback is enabled (``fallbacks: "default"``); a refusal of the whole chain
  raises ``LLMRefusalError`` and the rule becomes ``needs_review``.
- Current Claude models reject ``temperature``; reproducibility comes from the response cache and
  recorded responses instead (spec 11.3 asks for temperature 0 - see docs/privacy-and-llm.md).
- The SDK reads credentials from the environment (``ANTHROPIC_API_KEY`` or an ``ant`` profile).
- A request's ``document`` (the whole draft) is sent as its own block with ``cache_control``, so
  several checks of the same draft read it from the prompt cache instead of paying for it again.
- Token usage is added up in ``usage`` (counts only, never text) so a run can report its cost.
"""

from __future__ import annotations

from typing import Any, cast

import anthropic
from anthropic.types.beta import BetaMessageParam, BetaOutputConfigParam, BetaTextBlockParam

from retractless.application.ports import LLMRefusalError, LLMRequest
from retractless.infrastructure.llm.base import LLMResponseError, Usage, parse_json_object

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicClient:
    def __init__(
        self,
        model_id: str = DEFAULT_MODEL,
        effort: str = "high",
        max_tokens: int = 16000,
        timeout: float = 120.0,
        client: anthropic.Anthropic | None = None,
        api_key: str | None = None,
    ) -> None:
        self._model = model_id
        self._effort = effort
        self._max_tokens = max_tokens
        # With no key given, the SDK reads ANTHROPIC_API_KEY (or an ``ant`` profile).
        self._client = client or anthropic.Anthropic(
            api_key=api_key, timeout=timeout, max_retries=2
        )
        self.usage = Usage()

    @property
    def model_id(self) -> str:
        return self._model

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        output_config = cast(
            BetaOutputConfigParam,
            {
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": request.json_schema},
            },
        )
        content: list[BetaTextBlockParam] = []
        if request.document:
            content.append(
                {"type": "text", "text": request.document, "cache_control": {"type": "ephemeral"}}
            )
        content.append({"type": "text", "text": request.user})
        messages: list[BetaMessageParam] = [{"role": "user", "content": content}]
        response = self._client.beta.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=request.system,
            messages=messages,
            output_config=output_config,
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        self._add_usage(response.usage)
        if response.stop_reason == "refusal":
            raise LLMRefusalError("the model declined this request")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise LLMResponseError(f"no text block (stop_reason={response.stop_reason})")
        return parse_json_object(text)

    def _add_usage(self, usage: Any) -> None:
        self.usage.requests += 1
        self.usage.input_tokens += usage.input_tokens or 0
        self.usage.output_tokens += usage.output_tokens or 0
        self.usage.cache_write_tokens += usage.cache_creation_input_tokens or 0
        self.usage.cache_read_tokens += usage.cache_read_input_tokens or 0

    def list_models(self) -> list[str]:
        return sorted(model.id for model in self._client.models.list())
