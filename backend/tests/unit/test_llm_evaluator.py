"""M5: LLM evaluator contract (spec 11) with a scripted client and adapters without network."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from retractless.application.check_document import CheckDocument
from retractless.application.engine.llm_evaluator import (
    OUTPUT_SCHEMA,
    SYSTEM_PROMPT,
    VERIFY_SYSTEM_PROMPT,
    LLMEvaluator,
    cache_key,
)
from retractless.application.ports import LLMRefusalError, LLMRequest, MissingRecordingError
from retractless.application.questions import context_from_answers
from retractless.domain.findings import FindingStatus
from retractless.infrastructure.llm.anthropic_client import AnthropicClient
from retractless.infrastructure.llm.cache import FileLLMCache, InMemoryLLMCache
from retractless.infrastructure.llm.local_openai_compatible import LocalChatClient
from retractless.infrastructure.llm.replay import RecordingLLMClient, ReplayLLMClient
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository
from tests.support.fake_llm import ScriptedLLMClient, verdict

REPO = YamlRulePackRepository()
DRILL = "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."
CA = context_from_answers({"regime": "ca"})


class Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def run(  # type: ignore[no-untyped-def]
    client: ScriptedLLMClient,
    text: str,
    rule_id: str,
    cache: InMemoryLLMCache | None = None,
    verify: bool = False,
    judgments: bool = True,
):
    evaluator = LLMEvaluator(
        client,
        REPO,
        cache or InMemoryLLMCache(),
        verify_failures=verify,
        judgments=judgments,
    )
    result = CheckDocument(REPO, Clock(), evaluator).execute(parse_text(text), CA, {rule_id})
    return result.report.findings[0]


def test_llm_fail_with_verified_quote() -> None:
    client = ScriptedLLMClient({"CA-DV-01": verdict("fail", [DRILL], ["how data was verified"])})
    finding = run(client, DRILL, "CA-DV-01")
    assert finding.status is FindingStatus.FAIL
    assert finding.evidence[0].quote == DRILL
    assert finding.missing_items == ["how data was verified"]


def test_fake_quote_downgrades_fail_to_needs_review() -> None:
    client = ScriptedLLMClient({"CA-DV-01": verdict("fail", ["Hole ZZ-99 returned 99 g/t Au"])})
    finding = run(client, DRILL, "CA-DV-01")
    assert finding.status is FindingStatus.NEEDS_REVIEW
    assert any("not found in the text" in n for n in finding.notes)
    assert finding.evidence  # falls back to the trigger sentence


def test_llm_pass() -> None:
    client = ScriptedLLMClient({"CA-DV-01": verdict("pass", [DRILL])})
    assert run(client, DRILL, "CA-DV-01").status is FindingStatus.PASS


def test_invalid_answer_becomes_needs_review() -> None:
    client = ScriptedLLMClient({"CA-DV-01": {"status": "maybe"}})
    assert run(client, DRILL, "CA-DV-01").status is FindingStatus.NEEDS_REVIEW


def test_provider_error_becomes_needs_review() -> None:
    assert run(ScriptedLLMClient(), DRILL, "CA-DV-01").status is FindingStatus.NEEDS_REVIEW


def test_hybrid_calls_llm_only_when_deterministic_is_inconclusive() -> None:
    client = ScriptedLLMClient(default=verdict("pass", [DRILL]))
    # CA-QP-01 deterministic result is FAIL here (no QP) -> LLM not consulted
    assert run(client, DRILL, "CA-QP-01").status is FindingStatus.FAIL
    assert client.requests == []
    # CA-EX-02: sample type missing but location present -> needs_review -> LLM decides
    text = "Samples from the Main zone returned 4.2 g/t Au."
    finding = run(client, text, "CA-EX-02")
    assert [r.rule_id for r in client.requests] == ["CA-EX-02"]
    assert finding.status is FindingStatus.PASS


def test_cache_prevents_second_call_and_key_has_all_parts() -> None:
    client = ScriptedLLMClient(default=verdict("pass", [DRILL]))
    cache = InMemoryLLMCache()
    run(client, DRILL, "CA-DV-01", cache)
    run(client, DRILL, "CA-DV-01", cache)
    assert len(client.requests) == 1
    document = parse_text(DRILL)
    base = cache_key(document, "CA-DV-01", "1.0.0", "p1", "m1")
    assert base != cache_key(document, "CA-DV-01", "1.0.0", "p1", "m2")
    assert base != cache_key(document, "CA-DV-01", "1.0.1", "p1", "m1")
    assert base != cache_key(document, "CA-DV-01", "1.0.0", "p2", "m1")
    assert base != cache_key(parse_text(DRILL + " x"), "CA-DV-01", "1.0.0", "p1", "m1")


def test_prompt_contains_rule_block_ids_and_facts() -> None:
    client = ScriptedLLMClient(default=verdict("pass"))
    run(client, DRILL, "CA-QP-01")  # hybrid FAIL: no call
    run(client, "Samples from the Main zone returned 4.2 g/t Au.", "CA-EX-02")
    request = client.requests[0]
    assert request.system == SYSTEM_PROMPT
    assert request.json_schema == OUTPUT_SCHEMA
    assert "RULE CA-EX-02" in request.user
    assert "[b0]" in request.user
    assert "grade intervals" in request.user


def test_logs_never_contain_document_text(caplog: pytest.LogCaptureFixture) -> None:
    secret = "Hole SECRET-99 intersected 77.7 g/t Au over 3.0 m."
    client = ScriptedLLMClient(default=verdict("fail", [secret]))
    with caplog.at_level(logging.DEBUG, logger="retractless"):
        run(client, secret, "CA-DV-01")
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "SECRET-99" not in logged
    assert "77.7" not in logged
    assert "CA-DV-01" in logged


# --- adapters (no network) ---------------------------------------------------------------------


class _FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.response


def _fake_anthropic(stop_reason: str, text: str | None) -> tuple[Any, _FakeMessages]:
    content = [SimpleNamespace(type="text", text=text)] if text is not None else []
    usage = SimpleNamespace(
        input_tokens=10,
        output_tokens=5,
        cache_creation_input_tokens=100,
        cache_read_input_tokens=0,
    )
    messages = _FakeMessages(SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage))
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


REQUEST = LLMRequest(system="s", user="u", json_schema=OUTPUT_SCHEMA, rule_id="R", cache_key="k")


def test_anthropic_adapter_request_shape() -> None:
    fake, messages = _fake_anthropic("end_turn", json.dumps(verdict("pass")))
    client = AnthropicClient(client=fake)
    assert client.complete_json(REQUEST)["status"] == "pass"
    kwargs = messages.kwargs
    assert kwargs["model"] == "claude-opus-5-5"
    assert kwargs["output_config"]["format"] == {"type": "json_schema", "schema": OUTPUT_SCHEMA}
    assert kwargs["output_config"]["effort"] == "high"
    assert kwargs["fallbacks"] == "default"
    assert "temperature" not in kwargs
    assert client.usage.requests == 1
    assert client.usage.cache_write_tokens == 100


def test_anthropic_adapter_sends_the_draft_as_a_cached_block() -> None:
    fake, messages = _fake_anthropic("end_turn", json.dumps(verdict("pass")))
    AnthropicClient(client=fake).complete_json(REQUEST.model_copy(update={"document": "DRAFT"}))
    content = messages.kwargs["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "DRAFT", "cache_control": {"type": "ephemeral"}}
    assert content[1] == {"type": "text", "text": REQUEST.user}


def test_anthropic_adapter_refusal() -> None:
    fake, _ = _fake_anthropic("refusal", None)
    with pytest.raises(LLMRefusalError):
        AnthropicClient(client=fake).complete_json(REQUEST)


def test_local_adapter() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["temperature"] == 0
        assert body["response_format"]["type"] == "json_schema"
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(verdict("needs_review"))}}]}
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = LocalChatClient("http://localhost:11434/v1", "llama3.1", http=http)
    assert client.model_id == "local:llama3.1"
    assert client.complete_json(REQUEST)["status"] == "needs_review"


def test_record_and_replay(tmp_path: Path) -> None:
    recorder = RecordingLLMClient(ScriptedLLMClient(default=verdict("pass")), tmp_path)
    recorder.complete_json(REQUEST.model_copy(update={"cache_key": "abc123"}))
    replay = ReplayLLMClient(tmp_path, "scripted-model")
    assert (
        replay.complete_json(REQUEST.model_copy(update={"cache_key": "abc123"}))["status"] == "pass"
    )
    with pytest.raises(MissingRecordingError):
        replay.complete_json(REQUEST.model_copy(update={"cache_key": "fff000"}))


def test_file_cache_rejects_path_tricks(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="hex"):
        FileLLMCache(tmp_path).put("../x", {})


# --- second opinion on rule-based failures (real-world test round 6) -------------------------

NO_QP = DRILL  # technical content with no QP statement: CA-QP-01 fails on rules


def second_opinion(verdict_: str, quotes: list[str], reason: str = "r") -> dict[str, object]:
    return {
        "verdict": verdict_,
        "reason": reason,
        "quotes": [{"quote": q, "reason": "r"} for q in quotes],
    }


def test_rule_based_fail_is_sent_for_a_second_opinion_with_the_whole_draft() -> None:
    client = ScriptedLLMClient({"CA-QP-01": second_opinion("confirmed", [NO_QP], "no QP named")})
    finding = run(client, NO_QP, "CA-QP-01", verify=True)
    assert finding.status is FindingStatus.FAIL
    assert finding.notes[-1] == "AI check agreed: no QP named"
    request = client.requests[0]
    assert request.system == VERIFY_SYSTEM_PROMPT
    assert request.document is not None
    assert NO_QP in request.document
    assert "Items it says are missing" in request.user


def test_refuted_with_a_verified_quote_goes_to_review_not_pass() -> None:
    client = ScriptedLLMClient({"CA-QP-01": second_opinion("refuted", [NO_QP], "named below")})
    finding = run(client, NO_QP, "CA-QP-01", verify=True)
    assert finding.status is FindingStatus.NEEDS_REVIEW
    assert finding.notes[-1] == "AI check disagreed: named below"
    assert finding.evidence[0].quote == NO_QP


def test_refuted_without_a_verifiable_quote_stays_fail() -> None:
    client = ScriptedLLMClient(
        {"CA-QP-01": second_opinion("refuted", ["Jane Doe, P.Geo., is the QP"])}
    )
    finding = run(client, NO_QP, "CA-QP-01", verify=True)
    assert finding.status is FindingStatus.FAIL
    assert "no quote found in the text" in finding.notes[-1]


def test_unsure_goes_to_review() -> None:
    client = ScriptedLLMClient({"CA-QP-01": second_opinion("unsure", [])})
    assert run(client, NO_QP, "CA-QP-01", verify=True).status is FindingStatus.NEEDS_REVIEW


def test_provider_error_keeps_the_rule_based_fail() -> None:
    client = ScriptedLLMClient()  # no answer: raises
    finding = run(client, NO_QP, "CA-QP-01", verify=True)
    assert finding.status is FindingStatus.FAIL
    assert "could not run" in finding.notes[-1]


def test_verify_scope_leaves_judgment_rules_for_a_person() -> None:
    client = ScriptedLLMClient(default=verdict("pass", [DRILL]))
    finding = run(client, DRILL, "CA-DV-01", verify=True, judgments=False)
    assert finding.status is FindingStatus.NEEDS_REVIEW
    assert client.requests == []
