"""QP / CP evaluators: CA-QP-01, CA-QP-02, AU-CP-01, AU-CP-02, AU-CP-04, AU-ET-05, AU-HF-10."""

from __future__ import annotations

import re

from retractless.application.engine.evaluators.base import (
    first_match,
    make_finding,
    param_list,
    register,
    sentence_of,
    trigger_spans,
)
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts, QPMention
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS
APPROVAL_ROLES = re.compile(r"prepared|supervised|approved", re.IGNORECASE)
EMPLOYMENT = re.compile(
    r"employee|employed|consultant|contractor|independent|officer|director|related\s+party|"
    r"of\s+the\s+company|vice[- ]president|\bVP\b|manager|chief|president",
    re.IGNORECASE,
)


def _first_trigger(document: Document, profile: ContentProfile, rule: Rule) -> list[Span]:
    spans = trigger_spans(profile, rule)
    return [sentence_of(document, spans[0])] if spans else []


def _statement_spans(document: Document, mentions: list[QPMention]) -> list[Span]:
    return [sentence_of(document, m.span) for m in mentions]


@register("qp_named_with_relationship")
def qp_named_with_relationship(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-QP-01: the QP is named and the relationship to the issuer is stated (NI 43-101 s.3.1)."""
    mentions = list(facts.qp_mentions)
    named = [m for m in mentions if m.name]
    if any(m.relationship for m in named):
        return make_finding(rule, PASS, document, _statement_spans(document, named))
    if named:
        return make_finding(
            rule,
            FAIL,
            document,
            _statement_spans(document, named),
            missing=["relationship to the issuer"],
        )
    if any(m.designation for m in mentions):
        return make_finding(
            rule,
            REVIEW,
            document,
            _statement_spans(document, mentions),
            notes=["A designation was found but no person's name could be read."],
        )
    spans = _statement_spans(document, mentions) or _first_trigger(document, profile, rule)
    return make_finding(
        rule, FAIL, document, spans, missing=["QP name", "relationship to the issuer"]
    )


@register("qp_role_stated")
def qp_role_stated(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-QP-02: the statement says the QP prepared, supervised or approved the information."""
    mentions = list(facts.qp_mentions)
    if not mentions:
        return make_finding(
            rule, FAIL, document, _first_trigger(document, profile, rule), missing=["QP statement"]
        )
    if any(m.role and APPROVAL_ROLES.search(m.role) for m in mentions):
        return make_finding(rule, PASS, document, _statement_spans(document, mentions))
    if any(m.role for m in mentions):
        return make_finding(
            rule,
            REVIEW,
            document,
            _statement_spans(document, mentions),
            notes=[
                "The QP 'reviewed' or 'verified' the information; s.2.1 needs "
                "prepared, supervised or approved."
            ],
        )
    return make_finding(
        rule,
        FAIL,
        document,
        _statement_spans(document, mentions),
        missing=["that the QP prepared, supervised or approved the information"],
    )


CP_LABELS = {
    "name": "named Competent Person",
    "relationship": "whether the CP is an employee/related party, or else their employer",
    "professional_org": "the CP's professional organisation",
    "fairly_represents": "that the information fairly represents information prepared by the CP",
    "accurately_represents": "that the information accurately represents the available data",
}


def _cp_missing(document: Document, mention: QPMention, required: list[str]) -> list[str]:
    block = document.block_at(mention.span.start)
    text = block.text if block else ""
    checks = {
        "name": bool(mention.name),
        "relationship": bool(mention.relationship and EMPLOYMENT.search(mention.relationship)),
        "professional_org": bool(mention.professional_org),
        "fairly_represents": bool(re.search(r"fairly\s+represents?", text, re.IGNORECASE)),
        "accurately_represents": bool(
            re.search(r"accurately\s+(?:represents?|reflects?)", text, re.IGNORECASE)
        ),
    }
    return [CP_LABELS[item] for item in required if not checks[item]]


def _cp_statement(
    document: Document, facts: Facts, profile: ContentProfile, rule: Rule, default: list[str]
) -> Finding:
    required = param_list(rule, "required", default)
    mentions = [m for m in facts.qp_mentions if m.kind == "cp" or m.professional_org]
    if not mentions:
        return make_finding(
            rule,
            FAIL,
            document,
            _first_trigger(document, profile, rule),
            missing=[CP_LABELS[item] for item in required],
        )
    best = min(mentions, key=lambda m: len(_cp_missing(document, m, required)))
    missing = _cp_missing(document, best, required)
    status = PASS if not missing else (REVIEW if best.name and len(missing) == 1 else FAIL)
    return make_finding(rule, status, document, [sentence_of(document, best.span)], missing=missing)


@register("full_cp_statement")
def full_cp_statement(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-CP-01 / AU-ET-05: full CP statement (ASX LR 5.22(a)-(c); JORC cl.9 / cl.17)."""
    if profile.has(ProfileFlag.STREAMLINED_CP_STATEMENT) and not any(
        m.name for m in facts.qp_mentions
    ):
        spans = profile.spans(ProfileFlag.STREAMLINED_CP_STATEMENT)
        return make_finding(
            rule,
            FAIL,
            document,
            spans,
            notes=["Only a streamlined (cross-reference) CP statement was found."],
        )
    return _cp_statement(
        document,
        facts,
        profile,
        rule,
        ["name", "relationship", "professional_org", "fairly_represents"],
    )


@register("cp_accuracy_statement")
def cp_accuracy_statement(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-HF-10: named CP says the historical/foreign info accurately represents the data."""
    return _cp_statement(
        document,
        facts,
        profile,
        rule,
        ["name", "accurately_represents", "relationship", "professional_org"],
    )


@register("cp_consent")
def cp_consent(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-CP-02 reminder: the CP's prior written consent to form and context."""
    span = first_match(
        document,
        param_list(
            rule,
            "patterns",
            [
                r"consents?\s+to\s+the\s+inclusion",
                r"form\s+and\s+context",
            ],
        ),
    )
    if span:
        return make_finding(rule, PASS, document, [sentence_of(document, span)])
    return make_finding(
        rule,
        FAIL,
        document,
        _first_trigger(document, profile, rule),
        missing=["statement that the CP consents to the form and context"],
    )


@register("streamlined_not_for_target")
def streamlined_not_for_target(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-CP-04: a streamlined CP statement must not be used for an exploration target."""
    spans = profile.spans(ProfileFlag.STREAMLINED_CP_STATEMENT, ProfileFlag.EXPLORATION_TARGET)
    full = [m for m in facts.qp_mentions if m.name and m.professional_org and m.relationship]
    if full:
        return make_finding(
            rule,
            PASS,
            document,
            [m.span for m in full],
            notes=["A full CP statement is also present."],
        )
    return make_finding(rule, FAIL, document, [sentence_of(document, s) for s in spans])
