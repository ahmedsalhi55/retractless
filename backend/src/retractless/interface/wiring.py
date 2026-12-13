"""Composition root: builds the use case with concrete adapters (only place that knows both)."""

from __future__ import annotations

from retractless.application.check_document import CheckDocument
from retractless.application.ports import ReportRenderer
from retractless.infrastructure.clock import SystemClock
from retractless.infrastructure.render.html import HtmlRenderer
from retractless.infrastructure.render.json import JsonRenderer
from retractless.infrastructure.render.text import TextRenderer
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository


def build_check_document(use_llm: bool = True, checklist: bool = True) -> CheckDocument:
    """The product runs in checklist mode; ``checklist=False`` shows raw rule results."""
    llm = None
    if use_llm:
        from retractless.infrastructure.llm.factory import llm_evaluator_from_env

        llm = llm_evaluator_from_env()
    return CheckDocument(YamlRulePackRepository(), SystemClock(), llm, checklist=checklist)


def renderer_for(name: str, show_pass: bool = False) -> ReportRenderer:
    if name == "json":
        return JsonRenderer()
    if name == "html":
        return HtmlRenderer()
    if name == "pdf":
        from retractless.infrastructure.render.pdf import PdfRenderer

        return PdfRenderer()
    return TextRenderer(show_pass=show_pass)
