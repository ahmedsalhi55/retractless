"""Loads and runs golden cases (shared by the golden tests and the eval report)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from retractless.application.check_document import CheckDocument
from retractless.application.questions import context_from_answers
from retractless.domain.findings import Finding, FindingStatus
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

CASES_FILE = Path(__file__).with_name("cases.yaml")
OPEN = (FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW)


@dataclass(frozen=True)
class GoldenCase:
    id: str
    text: str
    regime: str
    source: str
    expected: list[str] = field(default_factory=list)
    clean: bool = False
    answers: dict[str, Any] = field(default_factory=dict)


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def load_cases() -> list[GoldenCase]:
    data = yaml.safe_load(CASES_FILE.read_text(encoding="utf-8"))
    return [
        GoldenCase(
            id=c["id"],
            text=c["text"],
            regime=c["regime"],
            source=c["source"],
            expected=list(c.get("expected", [])),
            clean=bool(c.get("clean", False)),
            answers=dict(c.get("answers", {})),
        )
        for c in data["cases"]
    ]


def run_case(case: GoldenCase, repository: YamlRulePackRepository | None = None) -> list[Finding]:
    use_case = CheckDocument(repository or YamlRulePackRepository(), _Clock())
    context = context_from_answers({"regime": case.regime, **case.answers})
    return use_case.execute(parse_text(case.text), context).report.findings


def raised(findings: list[Finding]) -> set[str]:
    return {f.rule_id for f in findings if f.status in OPEN}


def deterministic_fails(findings: list[Finding]) -> set[str]:
    return {f.rule_id for f in findings if f.status is FindingStatus.FAIL}
