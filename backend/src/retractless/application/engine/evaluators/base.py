"""Evaluator registry and helpers. Every evaluator has the signature
``evaluate(document, facts, profile, context, rule) -> Finding`` (spec 16)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence

from retractless.application.engine.sentences import sentence_containing, sentence_spans
from retractless.application.questions import CheckContext
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import Facts
from retractless.domain.findings import Evidence, Finding, FindingStatus
from retractless.domain.profile import ContentProfile
from retractless.domain.rules import Rule

Evaluator = Callable[[Document, Facts, ContentProfile, CheckContext, Rule], Finding]
REGISTRY: dict[str, Evaluator] = {}
MAX_EVIDENCE = 5


def register(name: str) -> Callable[[Evaluator], Evaluator]:
    def decorator(function: Evaluator) -> Evaluator:
        if name in REGISTRY:
            raise ValueError(f"evaluator {name!r} registered twice")
        REGISTRY[name] = function
        return function

    return decorator


def evidence(document: Document, span: Span, note: str | None = None) -> Evidence:
    return Evidence(quote=document.quote(span), start=span.start, end=span.end, note=note)


def sentence_of(document: Document, span: Span) -> Span:
    """The sentence around ``span`` (whole block if it cannot be split)."""
    block = document.block_at(span.start)
    if block is None:
        return span
    found = sentence_containing(sentence_spans(block.text, block.start), span.start)
    if found is None or found.end < span.end:
        return block.span if block.span.contains(span) else span
    return found


def block_of(document: Document, span: Span) -> Block | None:
    return document.block_at(span.start)


def trigger_spans(profile: ContentProfile, rule: Rule) -> list[Span]:
    return profile.spans(*rule.applies_when.profile_any, *rule.applies_when.profile_all)


def make_finding(
    rule: Rule,
    status: FindingStatus,
    document: Document,
    spans: Iterable[Span] = (),
    *,
    missing: Sequence[str] = (),
    notes: Sequence[str] = (),
    message: str | None = None,
    span_note: str | None = None,
) -> Finding:
    """Build a ``Finding`` from rule data; evidence spans are de-duplicated and capped."""
    unique = sorted({s for s in spans if s.end > s.start}, key=lambda s: (s.start, s.end))
    if status is FindingStatus.PASS:
        default = f"No issue found for: {rule.title}."
    elif status is FindingStatus.NEEDS_REVIEW:
        default = f"Could not decide automatically. {rule.message}"
    else:
        default = rule.message
    return Finding(
        rule_id=rule.id,
        status=status,
        severity=rule.severity.value,
        message=message or default,
        fix=rule.fix if status is not FindingStatus.PASS else None,
        evidence=[evidence(document, s, span_note) for s in unique[:MAX_EVIDENCE]],
        missing_items=list(missing),
        source_ref=rule.source_ref,
        title=rule.title,
        source_url=rule.source_url,
        check_kind=rule.check.kind.value,
        notes=list(notes),
    )


def compile_patterns(patterns: Iterable[str]) -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


def first_match(document: Document, patterns: Iterable[str]) -> Span | None:
    for pattern in compile_patterns(patterns):
        if match := pattern.search(document.text):
            return Span(start=match.start(), end=match.end())
    return None


def all_matches(text: str, patterns: Iterable[str], offset: int = 0) -> list[Span]:
    return [
        Span(start=offset + m.start(), end=offset + m.end())
        for pattern in compile_patterns(patterns)
        for m in pattern.finditer(text)
    ]


def param_list(rule: Rule, key: str, default: Sequence[str] = ()) -> list[str]:
    value = rule.check.params.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{rule.id}: params.{key} must be a list of strings")
    return list(value)
