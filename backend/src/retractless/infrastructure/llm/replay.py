"""Replay recorded LLM responses (tests and CI: no network). Records are keyed by cache key."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from retractless.application.ports import LLMClient, LLMRequest, MissingRecordingError
from retractless.infrastructure.llm.cache import FileLLMCache


class ReplayLLMClient:
    def __init__(self, directory: Path, model_id: str) -> None:
        self._store = FileLLMCache(directory)
        self._model = model_id

    @property
    def model_id(self) -> str:
        return self._model

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        recorded = self._store.get(request.cache_key)
        if recorded is None:
            raise MissingRecordingError(request.rule_id)
        return recorded


class RecordingLLMClient:
    """Wraps a real client and saves each response (used by ``make eval-live``)."""

    def __init__(self, inner: LLMClient, directory: Path) -> None:
        self._inner = inner
        self._store = FileLLMCache(directory)

    @property
    def model_id(self) -> str:
        return self._inner.model_id

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        response = self._inner.complete_json(request)
        self._store.put(request.cache_key, response)
        return response
