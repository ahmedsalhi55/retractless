"""Exploration-results evaluators: CA-EX-02/03/04/07, AU-ER-01/02/03, AU-MR-04."""

from __future__ import annotations

import re

from retractless.application.engine.classifier import assay_intervals
from retractless.application.engine.detectors.common import NUM
from retractless.application.engine.detectors.grade_interval import (
    CORE_LENGTH,
    TRUE_WIDTH,
    TRUE_WIDTH_UNKNOWN,
    WORD_NUM,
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
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW, FindingStatus.PASS

SAMPLE_TYPE = [
    r"drill\s+core|\bcore\s+samples?|half[- ]core|quarter[- ]core|\b(?:NQ|HQ|PQ|BQ)\b|"
    r"reverse[- ]circulation|\bRC\b|\bchips?\b|channel\s+samples?|grab\s+samples?|trench|"
    r"soil\s+samples?|rock\s+samples?|outcrop|bulk\s+samples?|stream\s+sediment|till\s+samples?|"
    r"diamond\s+drill|\bcore\b"
]
LOCATION = [
    r"\bUTM\b|easting|northing|coordinates|latitude|longitude|\bkm\s+(?:north|south|east|west)|"
    r"located\s+(?:at|on|in|within|approximately)|figure\s+\d|\bmap\b|collar|\bzone\b|"
    r"\bprospect\b|\btarget\b"
]
HOLE_LOCATION = [
    r"\bUTM\b|easting|northing|coordinates|latitude|longitude|collar(?:ed)?\s+(?:at|location)|"
    r"\b\d{5,7}\s?m?[EN]\b"
]
AZIMUTH = [r"azimuth|\bazi\b|\baz\.|bearing|\b\d{1,3}\s?°\s?(?:azimuth|az)?"]
DIP = [r"\bdips?\b|\bdipping\b|inclination|\binclined\b|-\d{2}\s?°|\bvertical\b"]
DEPTH = [r"\bfrom\s+[\d.]+\s?(?:m|ft)?\s+to\s+[\d.]+|depth|down[- ]?hole|\bat\s+[\d.]+\s?m\b"]
PROCEDURE = [
    r"fire\s+assay|aqua\s+regia|four[- ]acid|4[- ]acid|\bICP(?:-?(?:AES|MS|OES))?\b|"
    r"atomic\s+absorption|\bAAS?\b|gravimetric|screen(?:ed)?\s+metallics?|sodium\s+peroxide|"
    r"fusion|\bXRF\b|photon\s?assay|leachwell|cyanide\s+leach|\bLECO\b"
]
SAMPLE_SIZE = [
    r"\b\d+\s?(?:g|gram|kg)\b|\b\d+-gram|\bcharge\b|\baliquot\b|pulveri[sz]ed\s+to|crushed\s+to"
]
LAB_RELATIONSHIP = [r"independent|ISO/?IEC\s?17025|accredited|not\s+related|related\s+party"]
OMISSION_EXPLAINED = [
    r"(?:omitted|not\s+(?:been\s+)?(?:included|provided|reported)|excluded)\b[^.]{0,100}"
    r"(?:because|as|since|not\s+material)|considered\s+not\s+material"
]


def _trigger(document: Document, profile: ContentProfile, rule: Rule) -> list[Span]:
    spans = trigger_spans(profile, rule)
    return [sentence_of(document, spans[0])] if spans else []


def _found(document: Document, patterns: list[str]) -> Span | None:
    return first_match(document, patterns)


@register("sample_location_type")
def sample_location_type(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-EX-02: location and type of samples (NI 43-101 s.3.3(2)(a))."""
    has_coordinates = any({"easting", "northing"} <= set(t.columns) for t in facts.drill_tables)
    type_span = _found(document, SAMPLE_TYPE)
    location = _found(document, LOCATION) or (
        facts.drill_tables[0].span if has_coordinates else None
    )
    missing = [
        label
        for label, span in (("sample type", type_span), ("sample location", location))
        if span is None
    ]
    spans = [sentence_of(document, s) for s in (type_span, location) if s] or _trigger(
        document, profile, rule
    )
    status = PASS if not missing else (FAIL if len(missing) == 2 else REVIEW)
    return make_finding(rule, status, document, spans, missing=missing)


def _table_columns(facts: Facts) -> set[str]:
    return {column for table in facts.drill_tables for column in table.columns}


@register("drill_hole_details")
def drill_hole_details(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-EX-03: hole location, azimuth, dip and depth of sampled intervals (s.3.3(2)(b))."""
    columns = _table_columns(facts)
    items = {
        "hole location": bool({"easting", "northing"} <= columns)
        or bool(_found(document, HOLE_LOCATION)),
        "azimuth": "azimuth" in columns or bool(_found(document, AZIMUTH)),
        "dip": "dip" in columns or bool(_found(document, DIP)),
        "depth of the sampled intervals": bool({"from", "to"} <= columns or "depth" in columns)
        or bool(_found(document, DEPTH)),
    }
    missing = [name for name, ok in items.items() if not ok]
    spans = [t.span for t in facts.drill_tables] or _trigger(document, profile, rule)
    if not missing:
        return make_finding(rule, PASS, document, spans)
    status = FAIL if len(missing) == len(items) or not facts.drill_tables else REVIEW
    return make_finding(
        rule, status, document, _trigger(document, profile, rule) + spans, missing=missing
    )


# A length in the sentence that is not a depth ("from 55 m", "to 342 m", "at 45.2 m"): the width
# is probably there in a form the parser does not read, so the result is not a clear failure.
_LENGTH_IN_SENTENCE = re.compile(
    rf"(?<!from )(?<!to )(?<!at )(?<!and )(?<!depth of )(?<![-–\d.])"
    rf"\b(?:{NUM}|{WORD_NUM})(?:\s|-)?(?:metres?|meters?|feet|ft|m)\b",
    re.IGNORECASE,
)


def width_statement(document: Document) -> Span | None:
    for pattern in (CORE_LENGTH, TRUE_WIDTH_UNKNOWN, TRUE_WIDTH):
        if match := pattern.search(document.text):
            return Span(start=match.start(), end=match.end())
    return None


@register("widths_and_true_widths")
def widths_and_true_widths(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-EX-04 / AU-ER-03: widths given; true widths or a statement that they are unknown."""
    assays = assay_intervals(document, facts)
    with_width = [a for a in assays if a.width is not None]
    sentences_with_widths = {sentence_of(document, a.span) for a in with_width}
    drill_like = [
        a
        for a in assays
        if a.width is None
        and a.hole_id
        and sentence_of(document, a.span) not in sentences_with_widths
    ]
    unread = [
        a
        for a in drill_like
        if _LENGTH_IN_SENTENCE.search(document.quote(sentence_of(document, a.span)))
    ]
    drill_like = [a for a in drill_like if a not in unread]
    if not with_width and not drill_like and not unread:
        return make_finding(rule, PASS, document, [], notes=["No intervals with widths found."])
    missing: list[str] = []
    if drill_like:
        missing.append("interval width for each drill-hole grade")
    statement = width_statement(document)
    if statement is None:
        missing.append("true width, or a clear statement that true width is not known")
    evidence = [sentence_of(document, a.span) for a in (drill_like or with_width or unread)[:3]]
    if missing:
        return make_finding(rule, FAIL, document, evidence, missing=missing)
    if unread:
        return make_finding(
            rule,
            REVIEW,
            document,
            [sentence_of(document, a.span) for a in unread[:3]],
            notes=["A length is given near these grades but could not be read as their width."],
        )
    return make_finding(
        rule, PASS, document, [sentence_of(document, statement)] if statement else []
    )


@register("lab_details")
def lab_details(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """CA-EX-07: procedures, sample size, name and location of each lab, lab relationship."""
    labs = list(facts.lab_mentions)
    items = {
        "laboratory name": bool(labs),
        "laboratory location": any(lab.location for lab in labs),
        "analytical/testing procedures": bool(_found(document, PROCEDURE)),
        "sample size": bool(_found(document, SAMPLE_SIZE)),
        "relationship of the laboratory to the issuer": any(lab.relationship for lab in labs)
        or bool(_found(document, LAB_RELATIONSHIP)),
    }
    missing = [name for name, ok in items.items() if not ok]
    spans = [sentence_of(document, lab.span) for lab in labs] or _trigger(document, profile, rule)
    if not missing:
        return make_finding(rule, PASS, document, spans)
    hard = {"laboratory name", "laboratory location"} & set(missing)
    return make_finding(rule, FAIL if hard else REVIEW, document, spans, missing=missing)


def _er02_items(facts: Facts) -> dict[str, bool]:
    columns = _table_columns(facts)
    collar_depth = any(
        "depth" in t.columns and not {"from", "to"} & set(t.columns) for t in facts.drill_tables
    )
    return {
        "collar easting": "easting" in columns,
        "collar northing": "northing" in columns,
        "RL/elevation": "elevation" in columns,
        "dip": "dip" in columns,
        "azimuth": "azimuth" in columns,
        "down-hole width": "width" in columns or {"from", "to"} <= columns,
        "down-hole depth": "from" in columns or "depth" in columns,
        "end-of-hole depth": "end_of_hole" in columns or collar_depth,
    }


@register("drill_hole_table")
def drill_hole_table(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-ER-02: drill-hole information table (ASX LR 5.7.2) or an explanation of omissions."""
    missing = [name for name, ok in _er02_items(facts).items() if not ok]
    tables = [t.span for t in facts.drill_tables]
    if not missing:
        return make_finding(rule, PASS, document, tables)
    explanation = _found(document, OMISSION_EXPLAINED)
    if explanation:
        return make_finding(
            rule,
            REVIEW,
            document,
            [sentence_of(document, explanation)],
            missing=missing,
            notes=["An explanation for omitted data was found."],
        )
    return make_finding(
        rule, FAIL, document, tables or _trigger(document, profile, rule), missing=missing
    )


PREVIOUSLY_REPORTED = re.compile(
    r"\brefer\s+to\s+(?:the\s+)?(?:[\w&'’-]+\s+){0,3}?(?:announcement|news\s+release|press\s+release|"
    r"release|prospectus|report)s?\b|\bsee\s+(?:the\s+)?(?:ASX\s+|company'?s?\s+)?(?:announcement|news\s+release|"
    r"press\s+release|release)|(?:announcement|news\s+release|press\s+release|prospectus)\s+dated|"
    r"previously\s+(?:reported|announced|released)|as\s+(?:announced|reported)\s+(?:on|in)",
    re.IGNORECASE,
)


def previously_reported(document: Document, span: Span) -> bool:
    """The estimate's paragraph, or the one before or after it, points to an earlier release."""
    block = document.block_at(span.start)
    if block is None:
        return False
    index = document.block_index(block.id)
    nearby = document.blocks[max(0, index - 1) : index + 2]
    return any(PREVIOUSLY_REPORTED.search(b.text) for b in nearby)


@register("table1_appendix")
def table1_appendix(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-ER-01 / AU-MR-04: JORC Table 1 appendix with the required sections."""
    sections = param_list(rule, "sections", ["1", "2"])
    estimates = [f.span for f in facts.resource_figures]
    if "3" in sections and estimates and all(previously_reported(document, s) for s in estimates):
        return make_finding(
            rule,
            FindingStatus.NA,
            document,
            [],
            notes=["Every estimate quoted refers to an earlier announcement."],
        )
    table1 = all_matches(document.text, [r"\bJORC\s+Table\s+1\b|\bTable\s+1\b"])
    if not table1:
        return make_finding(
            rule,
            FAIL,
            document,
            _trigger(document, profile, rule),
            missing=[f"JORC Table 1 Section {s}" for s in sections],
        )
    found = {m.group(1) for m in re.finditer(r"\bSections?\s+(\d)", document.text, re.IGNORECASE)}
    for match in re.finditer(
        r"\bSections?\s+\d(?:\s*(?:,|and|&|to|-|–)\s*\d)+", document.text, re.IGNORECASE
    ):
        found |= set(re.findall(r"\d", match.group(0)))
        for low, high in re.findall(r"(\d)\s*(?:to|-|–)\s*(\d)", match.group(0)):
            found |= {str(n) for n in range(int(low), int(high) + 1)}
    missing = [f"JORC Table 1 Section {s}" for s in sections if s not in found]
    status = PASS if not missing else REVIEW
    return make_finding(rule, status, document, [sentence_of(document, table1[0])], missing=missing)
