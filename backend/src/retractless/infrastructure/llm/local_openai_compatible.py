"""Local models behind an OpenAI-compatible server (LM Studio, vLLM, llama.cpp). Kept for the
``RETRACTLESS_LLM_PROVIDER=local`` setting; the work is done by ``OpenAICompatibleClient``."""

from __future__ import annotations

import httpx

from retractless.infrastructure.llm.openai_compatible import OpenAICompatibleClient


class LocalChatClient(OpenAICompatibleClient):
    def __init__(
        self, base_url: str, model_id: str, timeout: float = 300.0, http: httpx.Client | None = None
    ) -> None:
        super().__init__(base_url, model_id, timeout=timeout, http=http, id_prefix="local:")
