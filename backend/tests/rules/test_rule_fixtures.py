"""Rule fixture tests, generated from the YAML fixtures of every enabled rule (spec 14.2).

Deterministic / hybrid / style rules run without an LLM. LLM-only rules need a recorded response
(``tests/rules/recordings``); without one the fixture is skipped (run ``make eval-live``).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from retractless.application.check_document import CheckDocument, LLMRuleEvaluator
from retractless.application.engine.llm_evaluator import LLMEvaluator
from retractless.application.ports import MissingRecordingError
from retractless.application.questions import CheckContext, context_from_answers
from retractless.domain.document import Document
from retractless.domain.findings import FindingStatus
from retractless.domain.profile import Regime
from retractless.domain.rules import CheckKind, Fixture, Rule
from retractless.infrastructure.llm.cache import InMemoryLLMCache
from retractless.infrastructure.llm.replay import ReplayLLMClient
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository
from tests.support.styling import styled_document

REPOSITORY = YamlRulePackRepository()
RECORDINGS = Path(__file__).with_name("recordings")
REPLAY_MODEL = os.environ.get("RETRACTLESS_REPLAY_MODEL", "claude-opus-5-5")


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def default_regime(rule: Rule) -> str:
    regimes = set(rule.applies_when.regime)
    return "both" if regimes == {Regime.CA, Regime.AU} else next(iter(regimes)).value.lower()


def fixture_context(rule: Rule, fixture: Fixture) -> CheckContext:
    answers: dict[str, object] = {"regime": default_regime(rule)}
    if rule.applies_when.doc_type:
        answers["doc_type"] = rule.applies_when.doc_type[0].value
    answers.update(fixture.context)
    return context_from_answers(answers)


def fixture_document(rule: Rule, fixture: Fixture) -> Document:
    styled = fixture.styled if fixture.styled is not None else rule.check.style
    return styled_document(fixture.text) if styled else parse_text(fixture.text)


def replay_evaluator() -> LLMEvaluator:
    return LLMEvaluator(
        ReplayLLMClient(RECORDINGS, REPLAY_MODEL),
        REPOSITORY,
        InMemoryLLMCache(),
        verify_failures=False,  # recordings cover the judgment rules only
    )


def evaluate_fixture(
    rule: Rule, fixture: Fixture, llm: LLMRuleEvaluator | None = None
) -> FindingStatus:
    use_case = CheckDocument(REPOSITORY, FixedClock(), llm)
    result = use_case.execute(
        fixture_document(rule, fixture), fixture_context(rule, fixture), rule_ids={rule.id}
    )
    findings = [f for f in result.report.findings if f.rule_id == rule.id]
    return findings[0].status if findings else FindingStatus.NA


def _cases() -> list[object]:
    cases: list[object] = []
    for pack in REPOSITORY.list_packs():
        for rule in pack.rules:
            if not rule.enabled:
                continue
            for kind, fixtures in (("fail", rule.fixtures.fail), ("pass", rule.fixtures.pass_)):
                for index, fixture in enumerate(fixtures):
                    cases.append(pytest.param(rule, kind, fixture, id=f"{rule.id}-{kind}-{index}"))
    return cases


@pytest.mark.parametrize(("rule", "kind", "fixture"), _cases())
def test_rule_fixture(rule: Rule, kind: str, fixture: Fixture) -> None:
    expected = fixture.expect or (FindingStatus.FAIL if kind == "fail" else FindingStatus.PASS)
    if rule.check.kind is not CheckKind.LLM:
        assert evaluate_fixture(rule, fixture) is expected
        return
    try:
        status = evaluate_fixture(rule, fixture, replay_evaluator())
    except MissingRecordingError:
        pytest.skip("LLM-only rule: no recorded response yet (run make eval-live)")
    if kind == "pass" and fixture.expect is None and status is FindingStatus.NA:
        status = FindingStatus.PASS
    assert status is expected
