"""Shared helpers for LLM adapters."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any


class LLMResponseError(ValueError):
    """The provider returned something that is not a JSON object."""


def parse_json_object(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMResponseError("response is not valid JSON") from exc
    if not isinstance(value, dict):
        raise LLMResponseError("response JSON is not an object")
    return value


@dataclass
class Usage:
    """Token counts for one run (never any text). ``input_tokens`` excludes cached tokens."""

    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


_SECRET_LIKE = re.compile(r"\b(?:sk|key|api)[-_][A-Za-z0-9_\-*.]{6,}", re.IGNORECASE)


def safe_error(message: str, secret: str | None = None, limit: int = 300) -> str:
    """A provider error message fit to show a user: the key (and anything key-shaped) removed."""
    if secret:
        message = message.replace(secret, "[key]")
    return _SECRET_LIKE.sub("[key]", message)[:limit]
