"""Rule and rule-pack model (spec 6.3, 8). Rules are data loaded from YAML, never hard-coded."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from retractless.domain.document import Frozen
from retractless.domain.findings import FindingStatus
from retractless.domain.profile import ProfileFlag, Regime


class Severity(StrEnum):
    MUST = "must_fix"
    SHOULD = "should_fix"
    CHECK = "check"


SEVERITY_ORDER: dict[Severity, int] = {Severity.MUST: 0, Severity.SHOULD: 1, Severity.CHECK: 2}


class CheckKind(StrEnum):
    DET = "deterministic"
    LLM = "llm"
    HYB = "hybrid"
    STYLE = "style"


class DocType(StrEnum):
    NEWS_RELEASE = "news_release"
    PRESENTATION = "presentation"
    WEBSITE = "website"
    OTHER = "other"


class PackStatus(StrEnum):
    IN_FORCE = "in_force"
    NOT_IN_FORCE = "not_in_force"
    QUALITY = "quality_checks"


class Applicability(Frozen):
    """When a rule applies. Empty profile lists mean "always" (for the regime and context)."""

    regime: list[Regime]
    profile_any: list[ProfileFlag] = []
    profile_all: list[ProfileFlag] = []
    doc_type: list[DocType] = []
    first_disclosure: bool | None = None
    material_project: bool | None = None


class CheckSpec(Frozen):
    kind: CheckKind
    evaluator: str | None = None
    llm_prompt: str | None = None
    style: bool = False  # also run the prominence/proximity evaluator (spec 11.4)
    params: dict[str, Any] = {}


class Fixture(Frozen):
    text: str
    expect: FindingStatus | None = None  # default: fail fixtures -> fail, pass fixtures -> pass
    context: dict[str, Any] = {}
    styled: bool | None = None  # evaluate with uniform style info (needed by STYLE checks)
    note: str | None = None


class Fixtures(Frozen):
    model_config = Frozen.model_config | {"populate_by_name": True}

    fail: list[Fixture] = []
    pass_: list[Fixture] = Field(default=[], alias="pass")


class Rule(Frozen):
    id: str
    title: str
    source_ref: str
    source_id: str
    severity: Severity
    applies_when: Applicability
    check: CheckSpec
    message: str
    fix: str | None = None
    why_it_matters: str | None = None
    requirement: str | None = None  # plain-language requirement given to the LLM
    required_items: list[str] = []
    fixtures: Fixtures = Fixtures()
    enabled: bool = False
    todo: list[str] = []
    pack_id: str = ""
    source_url: str | None = None
    # Checklist mode: only a rule whose failures proved right on unseen real releases may report
    # a likely problem on its own; others ask the user to confirm. ``proven_note`` says why.
    proven: bool = False
    proven_note: str = ""


class RuleSource(Frozen):
    id: str
    title: str
    url: str | None = None


class SectionMapping(Frozen):
    topic: str
    current_ref: str | None = None
    proposed_ref: str | None = None
    note: str | None = None


class RulePack(Frozen):
    id: str
    regime: Literal["CA", "AU", "COMMON"]
    title: str
    version: str
    status: PackStatus
    sources: list[RuleSource]
    rules: list[Rule] = []
    notes: list[str] = []
    section_mapping: list[SectionMapping] = []

    def source(self, source_id: str) -> RuleSource | None:
        return next((s for s in self.sources if s.id == source_id), None)
