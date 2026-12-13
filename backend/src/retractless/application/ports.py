"""Ports (abstract interfaces) implemented by infrastructure adapters (spec 5.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from retractless.domain.document import Document, Frozen
from retractless.domain.findings import Report
from retractless.domain.rules import RulePack


class UnsupportedFormatError(ValueError):
    """Raised by a parser for a file type it cannot read."""


class MissingRecordingError(LookupError):
    """A replayed LLM client has no recorded response for this request (tests only)."""


class LLMRefusalError(RuntimeError):
    """The provider declined to answer (e.g. ``stop_reason == "refusal"``)."""


class DocumentParser(Protocol):
    def supports(self, filename: str) -> bool: ...

    def parse(self, data: bytes, filename: str) -> Document: ...


class LLMRequest(Frozen):
    """One structured-output call (one rule per call, spec 11.1)."""

    system: str
    user: str
    json_schema: dict[str, Any]
    rule_id: str
    cache_key: str
    # Optional long, repeated prefix (the whole draft). Providers that support prompt caching
    # send it as a cached block before ``user``; others prepend it to ``user``.
    document: str | None = None

    def user_with_document(self) -> str:
        return f"{self.document}\n\n{self.user}" if self.document else self.user


class LLMClient(Protocol):
    @property
    def model_id(self) -> str: ...

    def complete_json(self, request: LLMRequest) -> dict[str, Any]: ...


class LLMCache(Protocol):
    def get(self, key: str) -> dict[str, Any] | None: ...

    def put(self, key: str, value: dict[str, Any]) -> None: ...


class RulePackRepository(Protocol):
    def list_packs(self) -> list[RulePack]: ...

    def get_pack(self, pack_id: str) -> RulePack: ...

    def read_prompt(self, pack_id: str, relative_path: str) -> str: ...


class ReportRenderer(Protocol):
    media_type: str

    def render(self, report: Report, document: Document) -> bytes: ...


class Clock(Protocol):
    def now(self) -> datetime: ...
