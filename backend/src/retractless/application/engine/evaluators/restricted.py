"""Restricted-disclosure evaluators: CA-RD-03, CA-RD-04, CA-RD-05, AU-ME-01, AU-ME-02."""

from __future__ import annotations

import re

from retractless.application.engine.evaluators.base import (
    first_match,
    make_finding,
    param_list,
    register,
    sentence_of,
)
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts, MetalEquivalent
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS
METAL_QUANTITY = re.compile(
    r"\b[\d,.]+\s?(?:Moz|koz|oz|ounces|Mlbs?|lbs?|pounds|tonnes\s+of\s+(?:copper|zinc|nickel|"
    r"lithium)|t\s+(?:Cu|Zn|Ni|copper|zinc|nickel))\b|\bounces\b",
    re.IGNORECASE,
)
VALUE_WORDS = re.compile(r"\bvalue[ds]?\b|\bworth\b", re.IGNORECASE)

DISCLOSURE_ITEMS = {
    "prices": [
        r"(?:US|C|A|AU)?\$\s?[\d,.]+\s*(?:/|per\s+)\s*(?:oz|ounce|lb|pound|t|tonne)",
        r"prices?\s+of\s+(?:US|C|A)?\$",
    ],
    "recoveries": [
        r"recover(?:y|ies)\s+(?:of|for|were|was|are|is|assumed|used)",
        r"\d+(?:\.\d+)?\s?%\s+(?:metallurgical\s+)?recover",
        r"\brecoveries\b",
    ],
    "formula": [
        r"\bformula\b",
        r"\b[A-Z][a-z]?(?:\s?Eq|Eq)\s*(?:\([^)]*\))?\s*=",
        r"calculated\s+(?:as|using|by)",
        r"=\s*[A-Z][a-z]?\s*(?:\(|g/t|%|\+|×|x)",
    ],
    "opinion": [r"potential\s+to\s+be\s+recovered\s+and\s+sold", r"recovered\s+and\s+sold"],
}
DISCLOSURE_LABELS = {
    "component_grades": "grade of each metal included in the equivalent",
    "prices": "assumed price for each metal",
    "recoveries": "assumed recovery for each metal and its basis",
    "formula": "the metal-equivalent formula",
    "opinion": "the company's opinion that all metals have reasonable potential to be recovered "
    "and sold",
}


@register("gross_metal_value")
def gross_metal_value(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-RD-03: no gross metal value of a deposit, sample or intercept (s.2.3(1)(c))."""
    in_situ = [m for m in facts.money_figures if m.context_kind == "in_situ_value"]
    if in_situ:
        return make_finding(rule, FAIL, document, [sentence_of(document, m.span) for m in in_situ])
    unclear = []
    for money in facts.money_figures:
        if money.context_kind == "price":
            continue
        sentence = document.quote(sentence_of(document, money.span))
        if METAL_QUANTITY.search(sentence) and VALUE_WORDS.search(sentence):
            unclear.append(sentence_of(document, money.span))
    if unclear:
        return make_finding(
            rule,
            REVIEW,
            document,
            unclear,
            notes=["A dollar figure appears next to a metal quantity."],
        )
    return make_finding(rule, PASS, document, [])


def _components(document: Document, facts: Facts, eq: MetalEquivalent) -> set[str]:
    """Distinct non-equivalent elements graded in the same sentence (or table) as ``eq``."""
    scope = sentence_of(document, eq.span)
    block = document.block_at(eq.span.start)
    if block is not None and block.kind == "table":
        scope = block.span
    return {
        g.element
        for g in facts.grade_intervals
        if scope.contains(g.span) and not g.element.endswith("Eq")
    }


def _graded_equivalents(document: Document, facts: Facts) -> list[MetalEquivalent]:
    found = [eq for eq in facts.metal_equivalents if eq.value is not None]
    for table in facts.drill_tables:
        if any(re.search(r"eq", h, re.IGNORECASE) for h in table.header):
            found.append(
                MetalEquivalent(
                    span=table.span,
                    text=table.text[:80],
                    label="Eq (table)",
                    base_element="",
                    value=0.0,
                )
            )
    return found


def component_problems(
    document: Document, facts: Facts, minimum: int
) -> tuple[list[Span], list[Span]]:
    """(equivalents with no component grades, equivalents with fewer than ``minimum``)."""
    none, few = [], []
    for eq in _graded_equivalents(document, facts):
        count = len(_components(document, facts, eq))
        if count == 0:
            none.append(sentence_of(document, eq.span))
        elif count < minimum:
            few.append(sentence_of(document, eq.span))
    return none, few


@register("metal_equivalent_components")
def metal_equivalent_components(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-RD-04: a metal-equivalent grade only with each metal's grade (s.2.3(1)(d))."""
    minimum = int(rule.check.params.get("min_component_elements", 2))
    none, few = component_problems(document, facts, minimum)
    if none:
        return make_finding(
            rule, FAIL, document, none, missing=["grade of each metal used in the equivalent"]
        )
    if few:
        return make_finding(
            rule,
            REVIEW,
            document,
            few,
            notes=["Only one component metal grade was found next to the equivalent."],
        )
    spans = [sentence_of(document, eq.span) for eq in facts.metal_equivalents[:2]]
    return make_finding(rule, PASS, document, spans)


@register("metal_equivalent_disclosure")
def metal_equivalent_disclosure(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-RD-05 / AU-ME-01 / AU-ME-02: prices, recoveries, formula (and opinion, grades)."""
    required = param_list(rule, "required", ["prices", "recoveries", "formula"])
    missing: list[str] = []
    for item in required:
        if item == "component_grades":
            none, _ = component_problems(document, facts, 2)
            ok = not none
        else:
            ok = first_match(document, DISCLOSURE_ITEMS[item]) is not None
        if not ok:
            missing.append(DISCLOSURE_LABELS[item])
    spans = [sentence_of(document, eq.span) for eq in facts.metal_equivalents[:3]]
    notes = []
    if (
        "prices" in required
        and re.search(r"spot\s+prices?", document.text, re.IGNORECASE)
        and DISCLOSURE_LABELS["prices"] in missing
    ):
        notes.append("A 'spot price' reference alone is not enough; state the assumed prices.")
    status = FAIL if missing else PASS
    return make_finding(rule, status, document, spans, missing=missing, notes=notes)
