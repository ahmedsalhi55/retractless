"""AI provider settings: presets, address safety, key handling, connectors and endpoints."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from retractless.application.ports import LLMRequest
from retractless.infrastructure.llm import providers
from retractless.infrastructure.llm.base import safe_error
from retractless.infrastructure.llm.ollama import OllamaClient, context_window
from retractless.infrastructure.llm.openai_compatible import OpenAICompatibleClient
from retractless.infrastructure.llm.providers import (
    PRESETS,
    AISettings,
    AISettingsError,
    build_client,
    check_address,
)
from retractless.interface.api import create_app
from tests.support.fake_llm import ScriptedLLMClient

KEY = "sk-test-0123456789abcdef"
SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
REQUEST = LLMRequest(system="s", user="u", json_schema=SCHEMA, rule_id="R", cache_key="k")
DRILL = "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."


# --- addresses ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["https://api.deepseek.com", "http://localhost:11434", "http://127.0.0.1:1234/v1"],
)
def test_allowed_addresses(url: str) -> None:
    assert check_address(url) == url


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("http://example.com/v1", "https"),
        ("ftp://example.com", "https"),
        ("https://user:pw@example.com", "key field"),
        ("https://10.0.0.5/v1", "private"),
        ("https://169.254.169.254/latest", "private"),
        ("", "empty"),
    ],
)
def test_rejected_addresses(url: str, reason: str) -> None:
    with pytest.raises(AISettingsError, match=reason):
        check_address(url)


def test_fixed_provider_ignores_a_typed_address() -> None:
    settings = AISettings(provider="deepseek", base_url="https://evil.example", api_key=KEY)
    assert settings.address() == "https://api.deepseek.com"


def test_presets_have_no_guessed_model_names_except_the_default_claude() -> None:
    defaults = {p.id: p.default_model for p in PRESETS if p.default_model}
    assert defaults == {"anthropic": "claude-opus-5-5"}


# --- building clients --------------------------------------------------------------------


def test_cloud_provider_needs_a_key() -> None:
    with pytest.raises(AISettingsError, match="needs an API key"):
        build_client(AISettings(provider="deepseek", model="m"))


def test_model_is_required_except_for_claude() -> None:
    with pytest.raises(AISettingsError, match="choose a model"):
        build_client(AISettings(provider="ollama"))
    assert build_client(AISettings(provider="anthropic", api_key=KEY)).model_id == "claude-opus-5-5"


def test_unknown_provider() -> None:
    with pytest.raises(AISettingsError, match="unknown AI provider"):
        build_client(AISettings(provider="nope", model="m"))


def test_safe_error_hides_the_key() -> None:
    message = safe_error(f"Incorrect API key provided: {KEY}. Also sk-other_123456789.", KEY)
    assert KEY not in message
    assert "sk-other" not in message


# --- OpenAI-format connector ----------------------------------------------------------------


def _openai(handler: Any) -> OpenAICompatibleClient:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatibleClient("https://api.example.com/v1", "m1", api_key=KEY, http=http)


def test_openai_format_sends_the_key_and_reads_usage() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"ok": true}'}}],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 7,
                    "prompt_tokens_details": {"cached_tokens": 60},
                },
            },
        )

    client = _openai(handler)
    assert client.complete_json(REQUEST) == {"ok": True}
    assert seen[0].headers["Authorization"] == f"Bearer {KEY}"
    assert str(seen[0].url) == "https://api.example.com/v1/chat/completions"
    assert client.usage.as_dict() == {
        "requests": 1,
        "input_tokens": 40,
        "output_tokens": 7,
        "cache_write_tokens": 0,
        "cache_read_tokens": 60,
    }


def test_openai_format_steps_down_to_json_mode_and_remembers_it() -> None:
    """DeepSeek-style: json_schema is rejected, json_object works."""
    formats: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        kind = (body.get("response_format") or {}).get("type")
        formats.append(kind)
        if kind == "json_schema":
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        assert "Answer with one JSON object only" in body["messages"][1]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    client = _openai(handler)
    client.complete_json(REQUEST)
    client.complete_json(REQUEST)
    assert formats == ["json_schema", "json_object", "json_object"]


def test_openai_format_strips_code_fences_and_reports_errors_without_the_key() -> None:
    answers = iter(
        [
            httpx.Response(
                200, json={"choices": [{"message": {"content": '```json\n{"ok": true}\n```'}}]}
            ),
            httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}}),
        ]
    )
    client = _openai(lambda request: next(answers))
    assert client.complete_json(REQUEST) == {"ok": True}
    with pytest.raises(RuntimeError) as error:
        client.complete_json(REQUEST)
    assert KEY not in safe_error(str(error.value), KEY)


def test_openai_format_lists_models() -> None:
    client = _openai(lambda r: httpx.Response(200, json={"data": [{"id": "b"}, {"id": "a"}]}))
    assert client.list_models() == ["a", "b"]


# --- Ollama -----------------------------------------------------------------------------------


def test_ollama_sets_a_context_window_that_fits_the_whole_draft() -> None:
    long = REQUEST.model_copy(update={"document": "x" * 60_000})
    assert context_window(long) >= 60_000 // 3
    assert context_window(REQUEST) == 8192
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"message": {"content": '{"ok": true}'}, "prompt_eval_count": 9, "eval_count": 3},
        )

    client = OllamaClient("m1", http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.complete_json(long) == {"ok": True}
    assert seen[0]["format"] == SCHEMA
    assert seen[0]["options"]["num_ctx"] == context_window(long)
    assert client.usage.input_tokens == 9


def test_ollama_lists_only_models_on_this_computer() -> None:
    tags = {
        "models": [
            {"name": "local-a", "size": 2_500_000_000},
            {"name": "beam:cloud", "size": 0},
            {"name": "remote-b", "size": 10, "remote_host": "https://ollama.com"},
        ]
    }
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=tags)))
    assert OllamaClient("m", http=http).list_models() == ["local-a"]


# --- API ---------------------------------------------------------------------------------------


@pytest.fixture
def api() -> TestClient:
    return TestClient(create_app())


def test_api_lists_providers(api: TestClient) -> None:
    ids = [p["id"] for p in api.get("/api/ai/providers").json()]
    assert ids[0] == "ollama"
    assert {"anthropic", "openai", "deepseek", "gemini", "mistral", "other"} <= set(ids)


def test_api_test_connection_reports_bad_settings(api: TestClient) -> None:
    answer = api.post("/api/ai/test", data={"provider": "deepseek", "model": "m"}).json()
    assert answer == {"ok": False, "message": "DeepSeek needs an API key"}


def test_api_check_rejects_unsafe_ai_address(api: TestClient) -> None:
    response = api.post(
        "/api/check",
        data={
            "text": DRILL,
            "ai_provider": "other",
            "ai_model": "m",
            "ai_base_url": "http://10.1.1.1",
        },
    )
    assert response.status_code == 400
    assert "AI settings" in response.json()["detail"]


def test_api_check_uses_the_settings_sent_and_never_echoes_or_logs_the_key(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    scripted = ScriptedLLMClient(
        default={
            "verdict": "confirmed",
            "reason": "no QP",
            "quotes": [{"quote": DRILL, "reason": "r"}],
        }
    )
    used: list[AISettings] = []

    def fake_build(settings: AISettings) -> ScriptedLLMClient:
        used.append(settings)
        return scripted

    monkeypatch.setattr(providers, "build_client", fake_build)
    caplog.set_level(logging.DEBUG)
    response = api.post(
        "/api/check",
        data={"text": DRILL, "ai_provider": "deepseek", "ai_model": "m1"},
        headers={"X-AI-Key": KEY},
    )
    assert response.status_code == 200
    body = response.json()
    assert used[0].api_key == KEY
    assert body["ai"]["provider"] == "DeepSeek"
    assert body["ai"]["model"] == "scripted-model"
    assert scripted.requests, "rule-based fails were sent for a second opinion"
    assert KEY not in response.text
    assert all(
        KEY not in (r.getMessage() + json.dumps(r.__dict__, default=str)) for r in caplog.records
    )


def test_api_render_uses_the_finished_result(api: TestClient) -> None:
    checked = api.post("/api/check", data={"text": DRILL}).json()
    response = api.post(
        "/api/render",
        json={"format": "html", "report": checked["report"], "document": checked["document"]},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "CA-QP-01" in response.text
