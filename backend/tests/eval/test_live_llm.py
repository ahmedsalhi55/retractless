"""Live LLM fixture run (``make eval-live``). Calls the real provider configured by
RETRACTLESS_LLM_PROVIDER and records each response into tests/rules/recordings so that CI can
replay them without network. Skipped unless RETRACTLESS_LIVE=1. Costs money - run deliberately."""

from __future__ import annotations

import os

import pytest

from retractless.application.engine.llm_evaluator import LLMEvaluator
from retractless.domain.findings import FindingStatus
from retractless.domain.rules import CheckKind, Fixture, Rule
from retractless.infrastructure.llm.cache import InMemoryLLMCache
from retractless.infrastructure.llm.factory import llm_client_from_env
from retractless.infrastructure.llm.replay import RecordingLLMClient
from tests.rules.test_rule_fixtures import RECORDINGS, REPOSITORY, _cases, evaluate_fixture

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("RETRACTLESS_LIVE") != "1", reason="set RETRACTLESS_LIVE=1"),
]


@pytest.mark.parametrize(("rule", "kind", "fixture"), _cases())
def test_live_fixture(rule: Rule, kind: str, fixture: Fixture) -> None:
    if rule.check.kind not in (CheckKind.LLM, CheckKind.HYB):
        pytest.skip("deterministic rule")
    client = llm_client_from_env()
    assert client is not None, "set RETRACTLESS_LLM_PROVIDER"
    evaluator = LLMEvaluator(RecordingLLMClient(client, RECORDINGS), REPOSITORY, InMemoryLLMCache())
    status = evaluate_fixture(rule, fixture, evaluator)
    expected = fixture.expect or (FindingStatus.FAIL if kind == "fail" else FindingStatus.PASS)
    if kind == "pass" and fixture.expect is None and status is FindingStatus.NA:
        status = FindingStatus.PASS
    assert status is expected
