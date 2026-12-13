"""AI providers a user can pick in the app (or in environment variables).

The key a user types is used for that request only: it is never stored, logged or returned. A
provider's address must be ``https`` unless it is this computer (local models), so a hosted
install cannot be pointed at internal ``http`` services.
"""

from __future__ import annotations

import ipaddress
from typing import Literal
from urllib.parse import urlparse

from retractless.application.engine.llm_evaluator import LLMEvaluator
from retractless.application.ports import LLMClient, LLMRequest
from retractless.domain.document import Frozen
from retractless.infrastructure.llm.base import Usage, safe_error
from retractless.infrastructure.llm.cache import InMemoryLLMCache
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

ProviderKind = Literal["anthropic", "openai", "ollama"]
Scope = Literal["verify", "all"]


class ProviderPreset(Frozen):
    id: str
    label: str
    kind: ProviderKind
    base_url: str
    needs_key: bool
    address_editable: bool
    default_model: str | None = None
    local: bool = False
    note: str = ""


# Addresses as documented by each provider (checked 13 Dec 2026). Models are listed from the
# provider ("Load models"), so no model names are guessed here.
PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        id="ollama",
        label="Local model (Ollama)",
        kind="ollama",
        base_url="http://localhost:11434",
        needs_key=False,
        address_editable=True,
        local=True,
        note="Runs on this computer. Free, and the draft never leaves it.",
    ),
    ProviderPreset(
        id="anthropic",
        label="Anthropic (Claude)",
        kind="anthropic",
        base_url="https://api.anthropic.com",
        needs_key=True,
        address_editable=False,
        default_model="claude-opus-5-5",
    ),
    ProviderPreset(
        id="openai",
        label="OpenAI",
        kind="openai",
        base_url="https://api.openai.com/v1",
        needs_key=True,
        address_editable=False,
    ),
    ProviderPreset(
        id="deepseek",
        label="DeepSeek",
        kind="openai",
        base_url="https://api.deepseek.com",
        needs_key=True,
        address_editable=False,
    ),
    ProviderPreset(
        id="gemini",
        label="Google Gemini",
        kind="openai",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        needs_key=True,
        address_editable=False,
    ),
    ProviderPreset(
        id="mistral",
        label="Mistral",
        kind="openai",
        base_url="https://api.mistral.ai/v1",
        needs_key=True,
        address_editable=False,
    ),
    ProviderPreset(
        id="other",
        label="Other (OpenAI-compatible)",
        kind="openai",
        base_url="",
        needs_key=False,
        address_editable=True,
        note="Any service or local server that accepts OpenAI-format requests "
        "(for example LM Studio at http://localhost:1234/v1).",
    ),
)
_BY_ID = {preset.id: preset for preset in PRESETS}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class AISettingsError(ValueError):
    """The settings cannot be used (unknown provider, bad address, missing key or model)."""


class AISettings(Frozen):
    provider: str
    model: str = ""
    base_url: str = ""
    api_key: str | None = None
    scope: Scope = "verify"

    def preset(self) -> ProviderPreset:
        try:
            return _BY_ID[self.provider]
        except KeyError as exc:
            raise AISettingsError(f"unknown AI provider {self.provider!r}") from exc

    def address(self) -> str:
        preset = self.preset()
        url = self.base_url if preset.address_editable and self.base_url else preset.base_url
        return check_address(url.strip())


def check_address(url: str) -> str:
    """https anywhere; http only on this computer. No credentials or private IPs in the URL."""
    if not url:
        raise AISettingsError("the provider address is empty")
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise AISettingsError("the provider address must start with https://")
    if parsed.username or parsed.password:
        raise AISettingsError("put the key in the key field, not in the address")
    local = host in _LOCAL_HOSTS
    if parsed.scheme == "http" and not local:
        raise AISettingsError("use https:// (plain http is only allowed for this computer)")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url
    if not ip.is_loopback and (ip.is_private or ip.is_link_local or ip.is_reserved):
        raise AISettingsError("private network addresses are not allowed")
    return url


def build_client(settings: AISettings) -> LLMClient:
    preset = settings.preset()
    address = settings.address()
    key = (settings.api_key or "").strip() or None
    if preset.needs_key and key is None:
        raise AISettingsError(f"{preset.label} needs an API key")
    model = settings.model.strip() or (preset.default_model or "")
    if preset.kind == "anthropic":
        from retractless.infrastructure.llm.anthropic_client import AnthropicClient

        return AnthropicClient(model_id=model or "claude-opus-5-5", api_key=key)
    if not model:
        raise AISettingsError("choose a model")
    if preset.kind == "ollama":
        from retractless.infrastructure.llm.ollama import OllamaClient

        return OllamaClient(model, base_url=address)
    from retractless.infrastructure.llm.openai_compatible import OpenAICompatibleClient

    return OpenAICompatibleClient(address, model, api_key=key, id_prefix=f"{preset.id}:")


def list_models(settings: AISettings) -> list[str]:
    preset = settings.preset()
    if preset.needs_key and not (settings.api_key or "").strip():
        raise AISettingsError(f"{preset.label} needs an API key")
    probe = settings.model_copy(update={"model": settings.model or "list-models"})
    client = build_client(probe)
    lister = getattr(client, "list_models", None)
    if lister is None:
        return []
    try:
        models: list[str] = lister()
    except Exception as exc:
        raise AISettingsError(safe_error(str(exc), settings.api_key)) from exc
    return models


_PING_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def test_connection(settings: AISettings) -> str:
    """Sends one tiny request. Returns a short message; raises ``AISettingsError`` on failure."""
    client = build_client(settings)
    try:
        answer = client.complete_json(
            LLMRequest(
                system="You are a connection test. Output only JSON matching the schema.",
                user='Reply with {"ok": true}.',
                json_schema=_PING_SCHEMA,
                rule_id="connection-test",
                cache_key="connection-test",
            )
        )
    except Exception as exc:
        raise AISettingsError(safe_error(str(exc), settings.api_key)) from exc
    if answer.get("ok") is not True:
        raise AISettingsError("the model answered, but not in the expected format")
    return f"Connected to {settings.preset().label} ({client.model_id})."


def evaluator_for(settings: AISettings) -> tuple[LLMEvaluator, LLMClient]:
    """A fresh evaluator per check: in-memory cache only, nothing kept after the request."""
    client = build_client(settings)
    evaluator = LLMEvaluator(
        client,
        YamlRulePackRepository(),
        InMemoryLLMCache(),
        verify_failures=True,
        judgments=settings.scope == "all",
    )
    return evaluator, client


def usage_of(client: LLMClient) -> Usage:
    usage = getattr(client, "usage", None)
    return usage if isinstance(usage, Usage) else Usage()
