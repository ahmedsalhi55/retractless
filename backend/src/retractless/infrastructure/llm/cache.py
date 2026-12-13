"""LLM response caches. Default: in-memory for one process (nothing written to disk).

``FileLLMCache`` is opt-in (``RETRACTLESS_LLM_CACHE_DIR``) because cached answers contain quotes
from confidential drafts. It is meant for recordings used by tests and evaluation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class InMemoryLLMCache:
    def __init__(self) -> None:
        self._data: dict[str, dict[str, Any]] = {}

    def get(self, key: str) -> dict[str, Any] | None:
        return self._data.get(key)

    def put(self, key: str, value: dict[str, Any]) -> None:
        self._data[key] = value


class FileLLMCache:
    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not key.isalnum():
            raise ValueError("cache keys must be hex digests")
        return self._dir / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._path(key)
        if not path.is_file():
            return None
        value: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return value

    def put(self, key: str, value: dict[str, Any]) -> None:
        self._path(key).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
