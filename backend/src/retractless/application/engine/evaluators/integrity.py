"""Integrity evaluators (quality checks, not regulations): GEN-AR-01, GEN-AR-02, GEN-UN-01,
GEN-CS-01, GEN-SF-01, GEN-DT-01."""

from __future__ import annotations

import re
from collections import defaultdict

from retractless.application.engine.arithmetic import (
    GPT_PER_OZ_PER_TON,
    check_contained,
    rounding_error,
    significant_digits,
    sum_check,
)
from retractless.application.engine.classifier import assay_intervals
from retractless.application.engine.evaluators.base import (
    first_match,
    make_finding,
    register,
    sentence_of,
)
from retractless.application.engine.evaluators.targets_language import headline_region
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts, GradeInterval, ResourceFigure
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS
SUBTOTALS = {
    "measured_indicated": ("measured", "indicated"),
    "proven_probable": ("proven", "probable"),
}
PROGRAMME = [
    r"\b(?:19|20)\d{2}\b[^.]{0,40}(?:drill|program|campaign|season)",
    r"(?:drill(?:ing)?|program(?:me)?|campaign)[^.]{0,40}\b(?:19|20)\d{2}\b",
    r"\bphase\s+(?:\d|one|two|three|i{1,3})\b",
    r"\b(?:winter|summer|spring|fall|autumn)\b",
]


@register("contained_metal_arithmetic")
def contained_metal_arithmetic(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-AR-01: contained metal ~ tonnes x grade (/31.1035 for g/t -> oz) within tolerance."""
    tolerance = float(rule.check.params.get("tolerance_pct", 2.0))
    rounding = bool(rule.check.params.get("use_rounding_tolerance", True))
    checks = [
        (f, c)
        for f in facts.resource_figures
        if (c := check_contained(f, tolerance, rounding)) is not None
    ]
    bad = [(f, c) for f, c in checks if not c.ok]
    if bad:
        return make_finding(
            rule, FAIL, document, [f.span for f, _ in bad], notes=[c.explanation for _, c in bad]
        )
    if not checks:
        return make_finding(
            rule, PASS, document, [], notes=["No tonnes x grade x metal sets found."]
        )
    return make_finding(
        rule,
        PASS,
        document,
        [f.span for f, _ in checks][:3],
        notes=[c.explanation for _, c in checks][:3],
    )


def _subtotal_problems(
    group: list[ResourceFigure], tolerance: float
) -> list[tuple[ResourceFigure, str]]:
    problems = []
    seen: dict[str, ResourceFigure] = {}
    for figure in group:
        earlier = seen.get(figure.category)
        if earlier is not None and earlier.category != "total" and earlier.tonnes != figure.tonnes:
            return []  # the same category twice with different figures: cannot tell which adds up
        seen[figure.category] = figure
    by_category = seen
    for combined, names in SUBTOTALS.items():
        if combined in by_category and all(n in by_category for n in names):
            problems += _compare(by_category[combined], [by_category[n] for n in names], tolerance)
    for index, figure in enumerate(group):
        if figure.category == "total":
            parts = [
                f for f in group[:index] if f.category not in SUBTOTALS and f.category != "total"
            ]
            if len(parts) >= 2:
                problems += _compare(figure, parts, tolerance)
    return problems


def _compare(
    total: ResourceFigure, parts: list[ResourceFigure], tolerance: float
) -> list[tuple[ResourceFigure, str]]:
    problems = []
    for field in ("tonnes", "contained"):
        stated = getattr(total, field)
        values = [getattr(p, field) for p in parts]
        if stated is None or any(v is None for v in values):
            continue
        allowed = max(tolerance, sum(rounding_error(getattr(p, f"{field}_text")) for p in parts))
        ok, error = sum_check(stated, values, allowed)
        if not ok:
            names = " + ".join(p.category_text for p in parts)
            problems.append(
                (
                    total,
                    f"{total.category_text} {field} {stated:,.0f} vs {names} = "
                    f"{sum(values):,.0f} ({error:+.1%})",
                )
            )
    return problems


@register("category_subtotals")
def category_subtotals(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-AR-02: category subtotals add up to stated totals."""
    tolerance = float(rule.check.params.get("tolerance_pct", 2.0)) / 100
    groups: dict[tuple[str | None, str | None, str], list[ResourceFigure]] = defaultdict(list)
    for figure in facts.resource_figures:
        # One table, or one sentence: a long highlights paragraph mixes different estimates.
        where = (
            figure.block_id
            if figure.source == "table"
            else str(sentence_of(document, figure.span).start)
        )
        groups[(where, figure.element, figure.kind)].append(figure)
    problems = [p for group in groups.values() for p in _subtotal_problems(group, tolerance)]
    if problems:
        return make_finding(
            rule,
            FAIL,
            document,
            [f.span for f, _ in problems],
            notes=[note for _, note in problems],
        )
    return make_finding(rule, PASS, document, [])


def _unit_groups(facts: Facts) -> list[tuple[str, dict[str, list[Span]]]]:
    # % with g/t or ppm is a normal convention (exact decimal conversion); metric vs imperial
    # grades (g/t vs oz/t) is the confusing mix, so units are grouped by system.
    by_element: dict[str, dict[str, list[Span]]] = defaultdict(lambda: defaultdict(list))
    for interval in facts.grade_intervals:
        system = "oz/t" if interval.unit == "oz/t" else "metric (g/t, ppm, %)"
        by_element[interval.element][system].append(interval.span)
    raw: dict[str, list[Span]] = defaultdict(list)
    lengths: dict[str, list[Span]] = defaultdict(list)
    for unit in facts.units:
        if unit.dimension == "grade" and unit.unit == "g/t":
            raw[unit.raw.lower()].append(unit.span)
    for interval in facts.grade_intervals:
        if interval.width_unit:
            lengths[interval.width_unit].append(interval.span)
    groups = [(f"{element} grades", dict(units)) for element, units in by_element.items()]
    return [*groups, ("grade notation (g/t vs gpt)", dict(raw)), ("interval widths", dict(lengths))]


@register("unit_consistency")
def unit_consistency(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-UN-01: units are clear and consistent (fixed conversion constants, never the LLM)."""
    notes: list[str] = []
    spans: list[Span] = []
    for label, units in _unit_groups(facts):
        if len(units) < 2:
            continue
        minority = sorted(units, key=lambda u: len(units[u]))[0]
        spans += units[minority]
        notes.append(
            f"{label}: mixed units {', '.join(sorted(units))}. Conversions: "
            f"1 oz/t ≈ {GPT_PER_OZ_PER_TON} g/t; 1 ppm = 1 g/t; 1 ft = 0.3048 m."
        )
    if notes:
        return make_finding(rule, FAIL, document, spans, notes=notes)
    return make_finding(rule, PASS, document, [])


def _key(interval: GradeInterval) -> tuple[float, float | None, str]:
    return (interval.value, interval.width, interval.element)


def _interval_mismatches(document: Document, facts: Facts, region: list[Span]) -> list[Span]:
    assays = [a for a in assay_intervals(document, facts) if a.hole_id]
    in_head = [a for a in assays if any(r.contains(a.span) for r in region)]
    body = [a for a in assays if a not in in_head]
    bad = []
    for head in in_head:
        same_hole = [b for b in body if b.hole_id == head.hole_id and b.element == head.element]
        if any(_contradicts(head, b) for b in same_hole) and not any(
            _key(b) == _key(head) for b in same_hole
        ):
            bad.append(head.span)
    for text in (a for a in body if a.source == "text" and a.width is not None):
        rows = [
            b
            for b in body
            if b.source == "table"
            and b.hole_id == text.hole_id
            and b.element == text.element
            and b.width is not None
            and abs((b.width or 0) - (text.width or 0)) < 0.01
        ]
        if rows and not any(same_grade(r, text) for r in rows):
            bad.append(text.span)
    return bad


_TO_GPT = {"g/t": 1.0, "ppm": 1.0, "%": 10_000.0, "ppb": 0.001}


def _in_gpt(value: float, unit: str) -> float | None:
    factor = _TO_GPT.get(unit)
    return value * factor if factor is not None else None


def same_grade(a: GradeInterval, b: GradeInterval) -> bool:
    """Equal after unit conversion and allowing for rounding of the less precise figure
    (0.16% Nb2O5 in the text matches 1,630 g/t in the table)."""
    if a.unit == b.unit:
        tolerance = max(
            rounding_error(f"{a.value}") * a.value, rounding_error(f"{b.value}") * b.value
        )
        return abs(a.value - b.value) <= tolerance + 1e-9
    ga, gb = _in_gpt(a.value, a.unit), _in_gpt(b.value, b.unit)
    if ga is None or gb is None:
        return False
    tolerance = max(rounding_error(f"{a.value}") * ga, rounding_error(f"{b.value}") * gb)
    return abs(ga - gb) <= tolerance + 1e-9


def _contradicts(a: GradeInterval, b: GradeInterval) -> bool:
    """Same width with a different grade, or same grade with a different width. A highlight
    that the body simply does not repeat is not a contradiction."""
    if a.width is None or b.width is None:
        return False
    same_width = abs(a.width - b.width) < 0.01
    return same_width != same_grade(a, b)


def _differs(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) > 1e-9


# "Total Selebi Mines Mineral Resource Estimate", "combined", "global" - but not "total 4.57 Blb".
_SCOPE = re.compile(
    r"\btotal\s+(?:[A-Za-z]+\s+){0,3}?(?:mineral\s+)?(?:resources?|reserves?|estimates?|MRE)\b|"
    r"\b(?:combined|global|overall|together)\b",
    re.IGNORECASE,
)


def _scope(document: Document, figure: ResourceFigure) -> bool:
    """True if the figure is a total across deposits ("Total Selebi Mines ... 41.95 Mt")."""
    return bool(_SCOPE.search(document.quote(sentence_of(document, figure.span))))


def _comparable(document: Document, a: ResourceFigure, b: ResourceFigure) -> bool:
    """Same category, metal and kind. A table's 'Total' row is the figure a headline quotes, so
    the total/part distinction is only drawn between sentences. Without a metal, two tonnages
    may belong to different deposits, so they are not compared."""
    if a.element is None or b.element is None:
        return False
    same_scope = (
        a.source == "table" or b.source == "table" or _scope(document, a) == _scope(document, b)
    )
    return a.category == b.category and a.element == b.element and a.kind == b.kind and same_scope


def _off(a: float | None, a_text: str | None, b: float | None, b_text: str | None) -> bool:
    """Different beyond the rounding of either figure ('1.6 Mt' and '1,578,110 t' agree)."""
    if a is None or b is None:
        return False
    allowed = max(rounding_error(a_text), rounding_error(b_text), 1e-9)
    return abs(a - b) > allowed * max(abs(a), abs(b))


def _resource_mismatches(document: Document, facts: Facts, region: list[Span]) -> list[Span]:
    figures = list(facts.resource_figures)
    head = [f for f in figures if any(r.contains(f.span) for r in region)]
    bad = []
    for figure in head:
        others = [f for f in figures if f not in head and _comparable(document, f, figure)]
        # Compare only what both state: a headline may give grade and ounces but no tonnes.
        if others and all(
            _off(o.tonnes, o.tonnes_text, figure.tonnes, figure.tonnes_text)
            or _off(o.grade, o.grade_text, figure.grade, figure.grade_text)
            for o in others
        ):
            bad.append(figure.span)
    return bad


def _same_estimate_other_tonnes(document: Document, facts: Facts) -> list[Span]:
    """Same category, grade and contained metal but a different tonnage: one of them is a typo
    ('509 Mt of Inferred ... 4.57 Blb of 0.41% CuEq' vs the table's 503 Mt, 0.41%, 4.57 Blb)."""
    figures = [
        f for f in facts.resource_figures if None not in (f.tonnes, f.grade, f.contained, f.element)
    ]
    bad: list[Span] = []
    for index, a in enumerate(figures):
        for b in figures[index + 1 :]:
            if not _comparable(document, a, b) or a.contained_unit != b.contained_unit:
                continue
            same = not _off(a.grade, a.grade_text, b.grade, b.grade_text) and not _off(
                a.contained, a.contained_text, b.contained, b.contained_text
            )
            if same and _off(a.tonnes, a.tonnes_text, b.tonnes, b.tonnes_text):
                bad += [a.span, b.span]
    return bad


@register("figure_consistency")
def figure_consistency(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-CS-01: the same figure is quoted identically in headline, body and tables."""
    region = headline_region(document)
    bad = (
        _interval_mismatches(document, facts, region)
        + _resource_mismatches(document, facts, region)
        + _same_estimate_other_tonnes(document, facts)
    )
    if bad:
        return make_finding(
            rule,
            FAIL,
            document,
            bad,
            notes=["The same hole/category is quoted with different figures."],
        )
    return make_finding(rule, PASS, document, [])


@register("false_precision")
def false_precision(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-SF-01: no false precision in estimates (e.g. '1,234,567 oz')."""
    limit = int(rule.check.params.get("max_significant_digits", 4))
    bad = [
        f.span
        for f in facts.resource_figures
        for text in (f.tonnes_text, f.contained_text)
        if text and re.search(r"\d{2,}", text.replace(",", "")) and significant_digits(text) > limit
    ]
    if bad:
        return make_finding(
            rule,
            FAIL,
            document,
            sorted(set(bad), key=lambda s: s.start),
            notes=[f"More than {limit} significant figures suggests false precision."],
        )
    return make_finding(rule, PASS, document, [])


@register("dates_present")
def dates_present(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """GEN-DT-01: estimates have an effective date; drill results have dates or programme context."""
    missing: list[str] = []
    spans: list[Span] = []
    estimates = profile.spans(ProfileFlag.RESOURCES, ProfileFlag.RESERVES)
    if estimates and not any(d.kind == "effective" for d in facts.date_mentions):
        missing.append("effective date of the estimate")
        spans.append(sentence_of(document, estimates[0]))
    drilling = profile.spans(ProfileFlag.DRILLING_RESULTS)
    if drilling and not (facts.date_mentions or first_match(document, PROGRAMME)):
        missing.append("date or programme context of the drill results")
        spans.append(sentence_of(document, drilling[0]))
    if missing:
        return make_finding(rule, FAIL, document, spans, missing=missing)
    return make_finding(rule, PASS, document, [])
