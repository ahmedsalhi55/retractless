"""Builds the LLM evaluator from environment variables. Default: no provider (nothing is sent).

RETRACTLESS_LLM_PROVIDER   none (default) | anthropic | ollama | openai | deepseek | gemini |
                           mistral | other | local (= other, kept for older setups)
RETRACTLESS_LLM_MODEL      model id (required except for anthropic: claude-opus-5-5)
RETRACTLESS_LLM_API_KEY    key for openai/deepseek/gemini/mistral/other (anthropic reads
                           ANTHROPIC_API_KEY)
RETRACTLESS_LLM_BASE_URL   address for ollama/other (RETRACTLESS_LOCAL_LLM_URL also accepted)
RETRACTLESS_LLM_EFFORT     low | medium | high (default) | xhigh | max   (anthropic only)
Users can instead pick a provider and paste their own key in the app (AI settings).
RETRACTLESS_LLM_CACHE_DIR  opt-in on-disk cache (contains quotes from drafts - keep private)
RETRACTLESS_LLM_CONFIRM_FLAGS  1 to let the LLM reject borderline profile flags
RETRACTLESS_LLM_VERIFY     1 (default) to have the LLM check every rule-based failure
RETRACTLESS_LLM_SCOPE      all (default) | verify  (verify: only check failures; judgment-only
                           rules are left for a person - much cheaper)
"""

from __future__ import annotations

import os
from pathlib import Path

from retractless.application.check_document import LLMRuleEvaluator
from retractless.application.engine.llm_evaluator import LLMEvaluator
from retractless.application.ports import LLMCache, LLMClient
from retractless.infrastructure.llm.cache import FileLLMCache, InMemoryLLMCache
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository


def llm_client_from_env() -> LLMClient | None:
    provider = os.environ.get("RETRACTLESS_LLM_PROVIDER", "none").strip().lower()
    if provider in ("", "none", "off"):
        return None
    if provider == "anthropic":
        from retractless.infrastructure.llm.anthropic_client import DEFAULT_MODEL, AnthropicClient

        return AnthropicClient(
            model_id=os.environ.get("RETRACTLESS_LLM_MODEL", DEFAULT_MODEL),
            effort=os.environ.get("RETRACTLESS_LLM_EFFORT", "high"),
        )
    from retractless.infrastructure.llm.providers import AISettings, build_client

    if provider == "local":
        provider = "other"
    base_url = os.environ.get("RETRACTLESS_LLM_BASE_URL") or os.environ.get(
        "RETRACTLESS_LOCAL_LLM_URL", ""
    )
    try:
        return build_client(
            AISettings(
                provider=provider,
                model=os.environ.get("RETRACTLESS_LLM_MODEL", ""),
                base_url=base_url,
                api_key=os.environ.get("RETRACTLESS_LLM_API_KEY"),
            )
        )
    except ValueError as exc:
        raise ValueError(f"RETRACTLESS_LLM_PROVIDER={provider}: {exc}") from exc


def cache_from_env() -> LLMCache:
    directory = os.environ.get("RETRACTLESS_LLM_CACHE_DIR")
    return FileLLMCache(Path(directory)) if directory else InMemoryLLMCache()


def llm_evaluator_from_env() -> LLMRuleEvaluator | None:
    client = llm_client_from_env()
    if client is None:
        return None
    return LLMEvaluator(
        client,
        YamlRulePackRepository(),
        cache_from_env(),
        confirm_flags=os.environ.get("RETRACTLESS_LLM_CONFIRM_FLAGS") == "1",
        verify_failures=os.environ.get("RETRACTLESS_LLM_VERIFY", "1") != "0",
        judgments=os.environ.get("RETRACTLESS_LLM_SCOPE", "all").strip().lower() != "verify",
    )
