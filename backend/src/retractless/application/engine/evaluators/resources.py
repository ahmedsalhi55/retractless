"""Resource/reserve evaluators: CA-MR-01..06, CA-EC-03, AU-MR-01."""

from __future__ import annotations

import re

from retractless.application.engine.classifier import standalone_metal_quantities
from retractless.application.engine.detectors.common import TONNAGE
from retractless.application.engine.detectors.resource_figure import (
    CATEGORY,
    COMBINES_INFERRED,
)
from retractless.application.engine.evaluators.base import (
    all_matches,
    first_match,
    make_finding,
    param_list,
    register,
    sentence_of,
    trigger_spans,
)
from retractless.application.engine.sentences import sentence_spans
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts, ResourceFigure
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS
COMPONENTS = {
    "measured_indicated": {"measured", "indicated"},
    "proven_probable": {"proven", "probable"},
    "mii": {"measured", "indicated", "inferred"},
    "indicated_inferred": {"indicated", "inferred"},
    "measured_inferred": {"measured", "inferred"},
}
PRICE_WORDING = [
    r"(?:gold|silver|copper|zinc|nickel|lead|lithium|spodumene|uranium|metal|commodity)\s+"
    r"prices?\s+(?:of|assumptions?|used|assumed|deck)",
    r"price\s+assumptions?|prices?\s+(?:used|assumed)\b|long[- ]term\s+prices?",
]
_TONNAGE = re.compile(TONNAGE)
_RESOURCE_WORD = re.compile(r"\bresources?\b|\breserves?\b", re.IGNORECASE)


def _trigger(document: Document, profile: ContentProfile, rule: Rule) -> list[Span]:
    spans = trigger_spans(profile, rule)
    return [sentence_of(document, spans[0])] if spans else []


def _spans(figures: list[ResourceFigure]) -> list[Span]:
    return [f.span for f in figures]


@register("cim_categories_only")
def cim_categories_only(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-01: only CIM categories; flags terms such as 'potential resource'."""
    bad = all_matches(document.text, param_list(rule, "forbidden_terms"))
    if bad:
        return make_finding(rule, FAIL, document, bad, span_note="non-CIM term")
    uncategorized = _uncategorized_sentences(document)
    if uncategorized:
        return make_finding(
            rule,
            REVIEW,
            document,
            uncategorized,
            notes=["A resource/reserve tonnage without a CIM category was found."],
        )
    return make_finding(rule, PASS, document, _spans(list(facts.resource_figures))[:2])


def _uncategorized_sentences(document: Document) -> list[Span]:
    found = []
    for block in document.blocks:
        if block.kind == "table":
            continue
        for sentence in sentence_spans(block.text, block.start):
            text = document.quote(sentence)
            if _RESOURCE_WORD.search(text) and _TONNAGE.search(text) and not CATEGORY.search(text):
                found.append(sentence)
    return found


def _combined_without_parts(figures: list[ResourceFigure]) -> list[ResourceFigure]:
    present = {f.category for f in figures}
    return [
        f for f in figures if f.category in COMPONENTS and not COMPONENTS[f.category] <= present
    ]


@register("categories_reported_separately")
def categories_reported_separately(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-02: each category separately; state whether resources include reserves."""
    figures = list(facts.resource_figures)
    missing: list[str] = []
    combined = _combined_without_parts(figures)
    if combined:
        missing.append("each category reported separately")
    kinds = {f.kind for f in figures}
    inclusion = facts.phrases_in("reserves_inclusion")
    if {"resource", "reserve"} <= kinds and not inclusion:
        missing.append("statement whether mineral resources include or exclude mineral reserves")
    if missing:
        return make_finding(rule, FAIL, document, _spans(combined or figures), missing=missing)
    return make_finding(rule, PASS, document, [p.span for p in inclusion] or _spans(figures)[:2])


def _inferred_total_rows(figures: list[ResourceFigure]) -> list[ResourceFigure]:
    """Table 'Total' rows whose tonnage equals a sum that includes inferred rows."""
    flagged = []
    for total in (f for f in figures if f.category == "total" and f.source == "table"):
        rows = [
            f
            for f in figures
            if f.block_id == total.block_id
            and f.element == total.element
            and f.category in {"measured", "indicated", "inferred"}
        ]
        if any(r.category == "inferred" for r in rows) and total.tonnes:
            parts = sum(r.tonnes or 0 for r in rows)
            if parts and abs(total.tonnes - parts) / parts < 0.02:
                flagged.append(total)
    return flagged


@register("inferred_not_added")
def inferred_not_added(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-03: inferred resources are not added to other categories (s.2.2(c))."""
    figures = list(facts.resource_figures)
    combined = [f for f in figures if f.category in COMBINES_INFERRED]
    combined += _inferred_total_rows(figures)
    if combined:
        return make_finding(rule, FAIL, document, _spans(combined))
    return make_finding(rule, PASS, document, _spans(figures)[:2])


@register("contained_needs_tonnes_grade")
def contained_needs_tonnes_grade(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-04: contained metal only with quantity and grade for each category (s.2.2(d))."""
    figures = list(facts.resource_figures)
    incomplete = [f for f in figures if f.contained and (f.tonnes is None or f.grade is None)]
    bad = [f for f in incomplete if not _given_elsewhere(f, figures)]
    loose = _deposit_wide_quantities(document, facts)
    if bad and not loose and _has_complete_figures(figures):
        return _incomplete_review(rule, document, bad)
    if bad or loose:
        missing = sorted(
            {"tonnage" for f in bad if f.tonnes is None} | {"grade" for f in bad if f.grade is None}
        )
        if loose:
            missing.append(
                "category, tonnage and grade for the deposit-wide contained-metal figure"
            )
        spans = _spans(bad) + [sentence_of(document, s) for s in loose]
        return make_finding(rule, FAIL, document, spans, missing=missing)
    return make_finding(rule, PASS, document, _spans(list(facts.resource_figures))[:2])


def _close(a: float | None, b: float | None, tolerance: float = 0.02) -> bool:
    return a is not None and b is not None and b != 0 and abs(a - b) / abs(b) <= tolerance


def _given_elsewhere(figure: ResourceFigure, figures: list[ResourceFigure]) -> bool:
    """A highlight such as "2.45 Moz at 1.00 g/t Au" whose tonnage is in the release's table:
    a complete figure for the same category and metal with the same grade or contained metal."""
    return any(
        other is not figure
        and other.tonnes is not None
        and other.grade is not None
        and other.category == figure.category
        and other.element == figure.element
        and (_close(other.grade, figure.grade) or _close(other.contained, figure.contained))
        for other in figures
    )


def _has_complete_figures(figures: list[ResourceFigure]) -> bool:
    return any(f.tonnes is not None and f.grade is not None for f in figures)


def _incomplete_review(rule: Rule, document: Document, figures: list[ResourceFigure]) -> Finding:
    return make_finding(
        rule,
        REVIEW,
        document,
        _spans(figures)[:3],
        notes=[
            "Some figures are given without tonnage or grade. Other figures in the release are "
            "complete: check that each of these is also given in full (for example in the "
            "resource table) for the same category."
        ],
    )


_ESTIMATE_CONTEXT = re.compile(
    r"mineral\s+resource|resource\s+estimate|\bMRE\b|deposit\s+(?:contains|hosts)", re.IGNORECASE
)
_POTENTIAL_BEFORE = re.compile(r"potential\s+(?:for|of)\s+(?:over\s+|up\s+to\s+)?$", re.IGNORECASE)


def _deposit_wide_quantities(document: Document, facts: Facts) -> list[Span]:
    """Contained metal stated for the whole deposit outside any categorized figure, e.g.
    "an estimated 600,000 tonnes of lithium carbonate equivalent" next to a resource estimate."""
    found = []
    for span in standalone_metal_quantities(document, facts):
        block = document.block_at(span.start)
        before = document.text[max(0, span.start - 40) : span.start]
        if (
            block is not None
            and _ESTIMATE_CONTEXT.search(block.text)
            and not _POTENTIAL_BEFORE.search(before)
        ):
            found.append(span)
    return found


HISTORICAL_TREATMENT = [
    r"historic(?:al)?\s+estimates?",
    r"not\s+treating\s+[^.]{0,80}\s+as\s+current",
    r"(?:qualified\s+person|\bQP\b)\s+has\s+not\s+(?:done|completed|undertaken)\s+sufficient\s+work",
]


@register("foreign_code_estimate")
def foreign_code_estimate(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-FC-01: an estimate under a foreign code (JORC, SAMREC, S-K 1300...) must be presented as
    a historical estimate unless NI 43-101 Part 7 allows reliance on that code (OSC refiling:
    Rock Tech Lithium, Feb 2025)."""
    codes = profile.spans(ProfileFlag.FOREIGN_CODE_ESTIMATE)
    treated = first_match(document, HISTORICAL_TREATMENT)
    if treated is not None:
        return make_finding(
            rule,
            PASS,
            document,
            [sentence_of(document, treated)],
            notes=["Presented as a historical estimate: the CA-HE rules apply."],
        )
    figures = _spans(list(facts.resource_figures))[:1]
    return make_finding(
        rule,
        FAIL,
        document,
        [sentence_of(document, s) for s in codes[:2]] + figures,
        missing=[
            "treatment as a historical estimate (s.2.4), or confirmation that NI 43-101 "
            "Part 7 allows reliance on the foreign code"
        ],
    )


@register("quantity_and_grade_per_category")
def quantity_and_grade_per_category(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-06: quantity and grade for each category (s.3.4(b))."""
    figures = list(facts.resource_figures)
    if not figures:
        return make_finding(
            rule,
            REVIEW,
            document,
            _trigger(document, profile, rule),
            notes=["No resource figures could be read."],
        )
    bad = [
        f
        for f in figures
        if (f.tonnes is None or f.grade is None) and not _given_elsewhere(f, figures)
    ]
    if bad and _has_complete_figures(figures):
        return _incomplete_review(rule, document, bad)
    if bad:
        missing = sorted(
            {f"tonnage for {f.category_text}" for f in bad if f.tonnes is None}
            | {f"grade for {f.category_text}" for f in bad if f.grade is None}
        )
        return make_finding(rule, FAIL, document, _spans(bad), missing=missing)
    return make_finding(rule, PASS, document, _spans(figures)[:2])


@register("effective_date")
def effective_date(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-MR-05: effective date of the estimate (s.3.4(a))."""
    effective = [d for d in facts.date_mentions if d.kind == "effective"]
    if effective:
        return make_finding(rule, PASS, document, [sentence_of(document, effective[0].span)])
    wording = first_match(document, [r"effective\s+date|effective\s+as\s+(?:of|at)"])
    if wording or facts.date_mentions:
        span = wording or facts.date_mentions[0].span
        return make_finding(
            rule,
            REVIEW,
            document,
            [sentence_of(document, span)],
            notes=["A date was found but it is not clearly the effective date."],
        )
    return make_finding(
        rule,
        FAIL,
        document,
        _trigger(document, profile, rule),
        missing=["effective date of the estimate"],
    )


@register("metal_price_assumptions")
def metal_price_assumptions(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-EC-03: metal price assumptions are stated for estimates/economics."""
    prices = [m.span for m in facts.money_figures if m.context_kind == "price"]
    wording = first_match(document, PRICE_WORDING)
    if wording is not None:
        prices.append(wording)
    if prices:
        return make_finding(rule, PASS, document, [sentence_of(document, s) for s in prices[:2]])
    return make_finding(
        rule,
        FAIL,
        document,
        _trigger(document, profile, rule),
        missing=["metal price assumption(s)"],
    )


AGGREGATED = [
    r"(?:resources?|reserves?)\s+(?:and|plus|&|\+)\s+(?:(?:mineral|ore)\s+)?(?:reserves?|resources?)"
    r"\s+(?:of|total|totall?ing|combined|together)",
    r"(?:combined|total|aggregate)\s+(?:mineral\s+)?(?:resources?\s+and\s+(?:ore\s+)?reserves?|"
    r"reserves?\s+and\s+(?:mineral\s+)?resources?)",
]


@register("resource_reporting_rules")
def resource_reporting_rules(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-MR-01: categories specified, no combining without details, contained metal only with
    tonnes and grade, no uncategorized 'global resource', resources not aggregated with reserves."""
    figures = list(facts.resource_figures)
    problems: list[tuple[str, list[Span]]] = [
        (
            "categories combined without individual category details",
            _spans(_combined_without_parts(figures)),
        ),
        (
            "contained metal reported without tonnes and grade",
            _spans([f for f in figures if f.contained and (f.tonnes is None or f.grade is None)]),
        ),
        (
            "'global resource' without categories",
            [
                sentence_of(document, p.span)
                for p in facts.phrases_in("global_resource")
                if not CATEGORY.search(document.quote(sentence_of(document, p.span)))
            ],
        ),
        ("mineral resources aggregated with ore reserves", all_matches(document.text, AGGREGATED)),
        (
            "no resource category specified",
            _spans([f for f in figures if f.category == "total"])
            if figures and all(f.category == "total" for f in figures)
            else [],
        ),
    ]
    failed = [(label, spans) for label, spans in problems if spans]
    if failed:
        return make_finding(
            rule,
            FAIL,
            document,
            [s for _, spans in failed for s in spans],
            missing=[label for label, _ in failed],
        )
    return make_finding(rule, PASS, document, _spans(figures)[:2])
