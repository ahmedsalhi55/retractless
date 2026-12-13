"""FastAPI REST API (M6). No business logic here: routes call use cases and renderers.

Privacy (spec 3.5): uploads are read into memory, never stored, and closed after the check;
nothing but metadata is logged. An AI key sent with a request (``X-AI-Key``) is used for that
request only and is never stored, logged or returned.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path
from typing import Annotated, Literal, cast

from fastapi import Body, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from retractless.application.check_document import CheckDocument
from retractless.application.ports import LLMClient, UnsupportedFormatError
from retractless.application.questions import QUESTIONS, Question, context_from_answers
from retractless.application.rule_catalog import (
    PackSummary,
    RuleExplanation,
    explain_rule,
    list_rule_packs,
)
from retractless.domain.document import Block, BlockKind, Document, Frozen, SourceFormat
from retractless.domain.findings import Report
from retractless.infrastructure.clock import SystemClock
from retractless.infrastructure.llm.factory import llm_client_from_env
from retractless.infrastructure.llm.providers import (
    PRESETS,
    AISettings,
    AISettingsError,
    ProviderPreset,
    evaluator_for,
    list_models,
    test_connection,
    usage_of,
)
from retractless.infrastructure.parsers import SUPPORTED_EXTENSIONS, parse_bytes, parse_text
from retractless.infrastructure.render.json import report_payload
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository
from retractless.interface.logging_setup import configure_logging
from retractless.interface.wiring import build_check_document, renderer_for

logger = logging.getLogger("retractless.api")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 500_000


class BlockView(Frozen):
    id: str
    kind: str
    start: int
    end: int


class DocumentView(Frozen):
    text: str
    source_format: str
    has_style_info: bool
    blocks: list[BlockView]


class AIUsageView(Frozen):
    """What the AI check used for this check: counts only. Billed by the provider to the user."""

    provider: str
    model: str
    local: bool = False  # ran on this computer: nothing billed, nothing sent out
    requests: int
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int


class CheckResponse(Frozen):
    report: Report
    document: DocumentView
    ai: AIUsageView | None = None


class AIModels(Frozen):
    models: list[str]


class AIConnection(Frozen):
    ok: bool
    message: str


class RenderRequest(Frozen):
    format: Literal["html", "pdf"]
    report: Report
    document: DocumentView


class PrivacyNotice(Frozen):
    ai_provider: str
    ai_model: str | None
    sent_to_ai: str
    retention: str
    storage: str
    your_own_ai: str = ""


def _privacy() -> PrivacyNotice:
    client = llm_client_from_env()
    if client is None:
        sent = "Nothing. No AI provider is configured; only rule-based checks run on this server."
    else:
        sent = (
            "For each judgment check: the rule text and the relevant document excerpt(s). "
            "Rule-based checks never leave this server."
        )
    return PrivacyNotice(
        ai_provider=os.environ.get("RETRACTLESS_LLM_PROVIDER", "none"),
        ai_model=client.model_id if client else None,
        sent_to_ai=sent,
        retention=os.environ.get(
            "RETRACTLESS_PROVIDER_RETENTION_NOTE",
            "See your AI provider agreement (configure zero/minimal retention).",
        ),
        storage="Drafts are processed in memory and not stored. Uploads are discarded after the "
        "check. Logs contain rule IDs, statuses and timings only - never document text.",
        your_own_ai="Off unless you turn it on in AI settings. A local model keeps the draft on "
        "this computer. A cloud provider receives the whole draft for each finding it checks, "
        "under your own account and that provider's terms. Your key is used for that check only "
        "and is never stored or logged by Retractless.",
    )


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="Retractless API",
        version="0.1.0",
        description="Pre-check of mining disclosure drafts. Advisory only - not legal "
        "advice or a compliance opinion.",
    )
    origins = [o for o in os.environ.get("RETRACTLESS_CORS_ORIGINS", "").split(",") if o]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["*"],
        )
    repository = YamlRulePackRepository()

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/questions")
    def questions() -> list[Question]:
        return QUESTIONS

    @app.get("/api/privacy")
    def privacy() -> PrivacyNotice:
        return _privacy()

    @app.get("/api/rulepacks")
    def rulepacks() -> list[PackSummary]:
        return list_rule_packs(repository)

    @app.get("/api/rules/{rule_id}")
    def rule(rule_id: str) -> RuleExplanation:
        try:
            return explain_rule(repository, rule_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="unknown rule") from exc

    @app.get("/api/ai/providers")
    def ai_providers() -> list[ProviderPreset]:
        return list(PRESETS)

    @app.post("/api/ai/models")
    def ai_models(
        provider: Annotated[str, Form()],
        base_url: Annotated[str, Form()] = "",
        x_ai_key: Annotated[str | None, Header(alias="X-AI-Key")] = None,
    ) -> AIModels:
        settings = AISettings(provider=provider, base_url=base_url, api_key=x_ai_key)
        try:
            return AIModels(models=list_models(settings))
        except AISettingsError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/ai/test")
    def ai_test(
        provider: Annotated[str, Form()],
        model: Annotated[str, Form()] = "",
        base_url: Annotated[str, Form()] = "",
        x_ai_key: Annotated[str | None, Header(alias="X-AI-Key")] = None,
    ) -> AIConnection:
        settings = AISettings(provider=provider, model=model, base_url=base_url, api_key=x_ai_key)
        try:
            return AIConnection(ok=True, message=test_connection(settings))
        except AISettingsError as exc:
            return AIConnection(ok=False, message=str(exc))

    @app.post(
        "/api/render",
        responses={200: {"content": {"text/html": {}, "application/pdf": {}}}},
    )
    def render(request: Annotated[RenderRequest, Body()]) -> Response:
        """Renders a finished check (downloads must not re-run the check or the AI)."""
        renderer = renderer_for(request.format)
        document = _document_from_view(request.document)
        return Response(
            renderer.render(request.report, document),
            media_type=renderer.media_type,
            headers={
                "Content-Disposition": f'attachment; filename="retractless-report.{request.format}"'
            },
        )

    @app.post(
        "/api/check",
        response_model=CheckResponse,
        responses={200: {"content": {"text/html": {}, "application/pdf": {}}}},
    )
    async def check(
        regime: Annotated[Literal["ca", "au", "both"], Form()] = "ca",
        doc_type: Annotated[
            Literal["news_release", "presentation", "website", "other"], Form()
        ] = "news_release",
        first_disclosure: Annotated[bool, Form()] = True,
        material_project: Annotated[bool, Form()] = True,
        text: Annotated[str | None, Form()] = None,
        file: Annotated[UploadFile | None, File()] = None,
        format: Annotated[Literal["json", "html", "pdf"], Form()] = "json",
        ai_provider: Annotated[str | None, Form()] = None,
        ai_model: Annotated[str, Form()] = "",
        ai_base_url: Annotated[str, Form()] = "",
        ai_scope: Annotated[Literal["verify", "all"], Form()] = "verify",
        x_ai_key: Annotated[str | None, Header(alias="X-AI-Key")] = None,
    ) -> Response:
        started = time.perf_counter()
        checker, client, settings = _checker(ai_provider, ai_model, ai_base_url, ai_scope, x_ai_key)
        document = await _read_input(text, file)
        context = context_from_answers(
            {
                "regime": regime,
                "doc_type": doc_type,
                "first_disclosure": first_disclosure,
                "material_project": material_project,
            }
        )
        result = await run_in_threadpool(checker.execute, document, context)
        logger.info(
            "check_done",
            extra={
                "count": len(result.report.findings),
                "source_format": document.source_format,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        if format == "json":
            payload = report_payload(result.report, result.document)
            if client is not None and settings is not None:
                payload["ai"] = {
                    "provider": settings.preset().label,
                    "model": client.model_id,
                    "local": settings.preset().local,
                    **usage_of(client).as_dict(),
                }
            return Response(json.dumps(payload), media_type="application/json")
        renderer = renderer_for(format)
        disposition = f'attachment; filename="retractless-report.{format}"'
        return Response(
            renderer.render(result.report, result.document),
            media_type=renderer.media_type,
            headers={"Content-Disposition": disposition},
        )

    return app


def _checker(
    provider: str | None,
    model: str,
    base_url: str,
    scope: Literal["verify", "all"],
    key: str | None,
) -> tuple[CheckDocument, LLMClient | None, AISettings | None]:
    """The AI settings sent with this request win over the server's environment settings."""
    if not provider or provider == "off":
        return build_check_document(), None, None
    settings = AISettings(
        provider=provider, model=model, base_url=base_url, api_key=key, scope=scope
    )
    try:
        evaluator, client = evaluator_for(settings)
    except AISettingsError as exc:
        raise HTTPException(status_code=400, detail=f"AI settings: {exc}") from exc
    checker = CheckDocument(YamlRulePackRepository(), SystemClock(), evaluator, checklist=True)
    return checker, client, settings


def _document_from_view(view: DocumentView) -> Document:
    blocks = [
        Block(
            id=b.id,
            kind=cast(BlockKind, b.kind),
            text=view.text[b.start : b.end],
            start=b.start,
            end=b.end,
        )
        for b in view.blocks
    ]
    return Document(
        text=view.text,
        blocks=blocks,
        source_format=cast(SourceFormat, view.source_format),
        has_style_info=view.has_style_info,
    )


async def _read_input(text: str | None, file: UploadFile | None) -> Document:
    if file is not None and file.filename:
        try:
            data = await file.read(MAX_UPLOAD_BYTES + 1)
        finally:
            await file.close()  # spooled temp file (if any) is deleted here
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="file larger than 10 MB")
        name = Path(file.filename).name
        try:
            return parse_bytes(data, name)
        except UnsupportedFormatError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except Exception as exc:  # corrupt files
            logger.warning("parse_error", extra={"error_type": type(exc).__name__})
            raise HTTPException(status_code=422, detail="the file could not be read") from exc
    if text and text.strip():
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=413, detail="text too long")
        return parse_text(text)
    raise HTTPException(
        status_code=400, detail=f"paste text or upload one of {SUPPORTED_EXTENSIONS}"
    )


app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export-openapi", metavar="PATH")
    args = parser.parse_args()
    if args.export_openapi:
        Path(args.export_openapi).write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
