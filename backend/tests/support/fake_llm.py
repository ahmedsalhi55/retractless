"""Scripted LLM client for unit tests. These answers are HAND-WRITTEN test doubles, not recorded
model output; they exercise the plumbing (schema, verification, caching, combination rules)."""

from __future__ import annotations

from typing import Any

from retractless.application.ports import LLMRequest


class ScriptedLLMClient:
    def __init__(
        self,
        answers: dict[str, dict[str, Any]] | None = None,
        default: dict[str, Any] | None = None,
        model_id: str = "scripted-model",
    ) -> None:
        self.answers = answers or {}
        self.default = default
        self.requests: list[LLMRequest] = []
        self._model = model_id

    @property
    def model_id(self) -> str:
        return self._model

    def complete_json(self, request: LLMRequest) -> dict[str, Any]:
        self.requests.append(request)
        answer = self.answers.get(request.rule_id, self.default)
        if answer is None:
            raise RuntimeError("no scripted answer")
        return {"rule_id": request.rule_id, **answer}


def verdict(
    status: str,
    quotes: list[str] | None = None,
    missing: list[str] | None = None,
    fix: str = "",
    confidence: float = 0.9,
) -> dict[str, Any]:
    return {
        "status": status,
        "evidence": [{"quote": q, "reason": "r"} for q in quotes or []],
        "missing_items": missing or [],
        "suggested_fix": fix,
        "confidence": confidence,
    }
