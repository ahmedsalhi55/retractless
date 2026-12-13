"""Exploration-target and language evaluators: CA-ET-01, AU-ET-01, AU-ET-04, CA-LN-01,
CA-LN-02, AU-LN-01."""

from __future__ import annotations

import re

from retractless.application.engine.evaluators.base import (
    all_matches,
    make_finding,
    param_list,
    register,
    sentence_of,
)
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import ExplorationTargetFigure, Facts
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS
NEGATING = re.compile(
    r"(?:estimat\w*|defin\w*|delineat\w*|result\w*\s+in|insufficient|\bnot\b|\bno\b|\bnor\b|"
    r"uncertain|conceptual|exploration\s+to\s+estimate|in\s+the\s+estimation\s+of)"
    r"[^.]{0,60}$",
    re.IGNORECASE,
)
RESOURCE_TERM = re.compile(r"\b(resources?|reserves?)\b", re.IGNORECASE)
CONTEXT_WORDS = re.compile(
    r"resource|reserve|deposit|drill|intersect|intercept|exploration|discovery|grade|tonnes|"
    r"minerali[sz]",
    re.IGNORECASE,
)


def _range_problems(figure: ExplorationTargetFigure, required: list[str]) -> list[str]:
    problems = []
    if "tonnes" in required and not figure.has_tonnes_range:
        problems.append("tonnage given as a range")
    if "grade" in required and not figure.has_grade_range:
        problems.append("grade given as a range")
    return problems


def _resource_word_problems(document: Document, figure: ExplorationTargetFigure) -> list[Span]:
    """'Resource'/'Reserve' used to describe the target (negated caution wording excluded)."""
    text = document.quote(figure.span)
    spans = []
    for match in RESOURCE_TERM.finditer(text):
        if not NEGATING.search(text[: match.start()]):
            spans.append(
                Span(start=figure.span.start + match.start(), end=figure.span.start + match.end())
            )
    return spans


@register("exploration_target_ranges")
def exploration_target_ranges(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-ET-01 / AU-ET-01: target given as ranges; not called a resource/reserve."""
    required = param_list(rule, "require_ranges", ["tonnes", "grade"])
    forbid = bool(param_list(rule, "forbid_terms", []))
    figures = list(facts.exploration_targets)
    if not figures:
        spans = [sentence_of(document, s) for s in profile.spans(ProfileFlag.EXPLORATION_TARGET)]
        return make_finding(
            rule,
            REVIEW,
            document,
            spans[:2],
            notes=["The target's quantity and grade could not be read."],
        )
    missing: list[str] = []
    bad: list[Span] = []
    for figure in figures:
        problems = _range_problems(figure, required)
        words = _resource_word_problems(document, figure) if forbid else []
        if words:
            problems.append("the words 'Resource'/'Reserve' are not used for the target")
        if problems:
            bad.append(figure.span)
            missing.extend(p for p in problems if p not in missing)
    if bad:
        return make_finding(rule, FAIL, document, bad, missing=missing)
    return make_finding(rule, PASS, document, [f.span for f in figures])


def headline_region(document: Document) -> list[Span]:
    """The title (first block) plus bullet points under a 'Highlights' heading."""
    if not document.blocks:
        return []
    region = [document.blocks[0].span]
    in_highlights = False
    for block in document.blocks[1:]:
        if re.match(r"^\s*(?:highlights|key\s+points)\s*:?\s*$", block.text, re.IGNORECASE):
            in_highlights = True
            region.append(block.span)
        elif in_highlights and block.kind == "list_item":
            region.append(block.span)
        elif in_highlights:
            in_highlights = False
    return region


@register("exploration_target_not_headline")
def exploration_target_not_headline(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-ET-04: the exploration target is not a headline statement (JORC cl.17)."""
    region = headline_region(document)
    hits = [
        p.span
        for p in facts.phrases_in("exploration_target")
        if any(r.contains(p.span) for r in region)
    ]
    if hits:
        return make_finding(
            rule, FAIL, document, [r for r in region if any(r.contains(h) for h in hits)]
        )
    return make_finding(rule, PASS, document, [])


# Ore that was actually mined: "... from 11.1 million tons of skarn ore milled (Watson, 1984)".
PAST_PRODUCTION = re.compile(
    r"historic(?:al)?\s+production|past[- ]produc|\b(?:was|were)\s+(?:mined|milled|processed)\b|"
    r"\bore\s+(?:mined|milled|processed)\b[^.]{0,40}\b(?:1[89]\d\d|200\d|201\d)\b",
    re.IGNORECASE,
)


@register("ore_term_usage")
def ore_term_usage(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-LN-01: 'ore' is not used for mineral resources or exploration results."""
    hits = [
        h
        for h in facts.phrases_in("ore_term")
        if not PAST_PRODUCTION.search(document.quote(sentence_of(document, h.span)))
    ]
    if not hits:
        return make_finding(rule, PASS, document, [])
    in_context = [
        h.span for h in hits if CONTEXT_WORDS.search(document.quote(sentence_of(document, h.span)))
    ]
    if in_context:
        return make_finding(rule, FAIL, document, in_context, span_note="'ore'")
    return make_finding(rule, REVIEW, document, [h.span for h in hits])


@register("forbidden_terms")
def forbidden_terms(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-LN-02 / AU-LN-01: promotional, emotive or vague terms listed in ``params.terms``."""
    zones = [p.span for p in facts.phrases_in("boilerplate")]
    hits = [
        h
        for h in all_matches(document.text, param_list(rule, "terms"))
        if not any(zone.contains(h) for zone in zones)  # "management estimates" in legal text
    ]
    if hits:
        return make_finding(rule, FAIL, document, hits, span_note="term to remove or justify")
    return make_finding(rule, PASS, document, [])
