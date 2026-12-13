"""Detector ``grade_interval``: assay grades with or without interval widths (spec 9).

Catches ``12.4 g/t Au over 3.0 m``, ``3.0 m @ 12.4 g/t Au``, ``1.25% Cu across 10.5 metres``,
``0.35 oz/t Au over 5 ft``, ``2,450 ppm Li2O over 14 m`` and flags true-width / core-length wording.
Structured table rows (numeric cells) are handled by the ``drill_table`` detector.
"""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import (
    GRADE,
    NUM,
    SP,
    BlockMatch,
    element_symbol,
    find_in_block,
    grade_unit,
    length_unit,
    sentence_text,
    to_float,
)
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import GradeInterval

_PAREN = rf"(?:{SP}?\([^()]{{0,90}}\))?"
NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
}
WORD_NUM = "|".join(NUMBER_WORDS)
# Widths as written in releases: "3.0 m", "13.0-metre", "four metres".
LENGTH = (
    rf"(?P<width>{NUM}|(?i:{WORD_NUM}))(?:{SP}|-)?"
    rf"(?P<wunit>(?i:metres|meters|metre|meter|feet|foot)|ft|m)(?![A-Za-z/])"
)
# Words allowed between a width and its grade: "4.00 m interval grading", "39 m drill intercept
# averaging", "80.1 meters of precious-metal mineralization at an average grade of". Words that
# usually mean the number is a depth or a distance stop the match.
_GAP_WORD = (
    r"(?!(?:and|or|from|to|depth|deep|deeper|below|above|down|including|includes|then|but|while|"
    r"where|which|north|south|east|west|north-?east|north-?west|south-?east|south-?west|away|"
    r"beyond|along|past|step|step-?out|laterally|vertically|apart|long|elevation)\b)"
    r"[A-Za-z][A-Za-z-]*"
)
_CONNECT = (
    r"(?:@|(?i:at|of|grading|graded|averaging|averaged|assaying|returning|returned|with|"
    r"carrying|containing))"
)
_GRADE_LEAD = rf"(?i:(?:an?{SP}+)?(?:average{SP}+)?(?:grade{SP}+)?(?:of{SP}+)?)?"
# "1,329.6 g/t Ag was intersected over 1.6 meters"
_VERB = (
    rf"(?:{SP}+(?:(?:was|were|is|are|has{SP}+been|have{SP}+been){SP}+)?"
    r"(?:intersected|intercepted|returned|encountered|obtained|reported|sampled|drilled))?"
)
_WIDTH_LEAD = (
    rf"(?:(?:an?|the){SP}+)?(?:(?:estimated{SP}+)?true{SP}+width{SP}+of{SP}+|core{SP}+length{SP}+of"
    rf"{SP}+|interval{SP}+of{SP}+|down{SP}?-?hole{SP}+(?:length|width){SP}+of{SP}+)?"
)
GRADE_FIRST = re.compile(
    rf"{GRADE}{_PAREN}{_VERB}{SP}*,?{SP}*(?i:over|across|along|for|within|on){SP}+{_WIDTH_LEAD}"
    rf"{LENGTH}"
)
WIDTH_FIRST = re.compile(
    rf"{LENGTH}{_PAREN}(?:{SP}+{_GAP_WORD}){{0,6}}?{SP}*{_CONNECT}{SP}*{_GRADE_LEAD}{GRADE}"
)
GRADE_ONLY = re.compile(GRADE)

TRUE_WIDTH_UNKNOWN = re.compile(
    r"true\s+(?:widths?|thickness(?:es)?)\s+(?:of\s+(?:the\s+)?[\w-]+(?:\s+[\w-]+)?\s+)?"
    r"(?:is\s+|are\s+|has\s+|have\s+)?(?:not\s+(?:yet\s+)?(?:been\s+)?(?:known|"
    r"determined|established|calculated)|unknown|cannot\s+be|can\s?not\s+be)",
    re.IGNORECASE,
)
CORE_LENGTH = re.compile(
    r"core\s+lengths?|down[- ]?hole\s+(?:lengths?|widths?|intervals?|intercepts?)|drilled\s+"
    r"(?:widths?|lengths?|intervals?)|apparent\s+widths?|interval\s+lengths?|sample\s+lengths?",
    re.IGNORECASE,
)
TRUE_WIDTH = re.compile(
    r"(?:estimated\s+)?true\s+(?:widths?|thickness(?:es)?)|\bETW\b", re.IGNORECASE
)
HOLE_ID = re.compile(r"\b(?!JORC|NI\b|LR\b)([A-Z]{1,6}[-_]?\d{2,4}(?:[-_]\d{1,4}[A-Z]?)*[A-Z]?)\b")


def width_value(text: str) -> float:
    return float(NUMBER_WORDS[text.lower()]) if text.lower() in NUMBER_WORDS else to_float(text)


def width_basis(sentence: str) -> tuple[bool | None, str | None]:
    """Classify width wording: True = true width, False = core/down-hole length or unknown."""
    if match := CORE_LENGTH.search(sentence):
        return False, match.group(0)
    if match := TRUE_WIDTH_UNKNOWN.search(sentence):
        return False, match.group(0)
    if match := TRUE_WIDTH.search(sentence):
        return True, match.group(0)
    return None, None


def hole_id_near(sentence: str, relative_pos: int) -> str | None:
    """Last hole ID before the grade in its sentence, else the first one after it."""
    before = [m.group(1) for m in HOLE_ID.finditer(sentence[:relative_pos])]
    if before:
        return before[-1]
    after = HOLE_ID.search(sentence, relative_pos)
    return after.group(1) if after else None


def _interval(document: Document, hit: BlockMatch, with_width: bool) -> GradeInterval:
    block, match = hit.block, hit.match
    sentence_span, sentence = sentence_text(document, block, hit.span().start)
    is_true, note = width_basis(sentence)
    relative = hit.span().start - sentence_span.start
    return GradeInterval(
        span=hit.span(),
        text=match.group(0),
        value=to_float(match.group("value")),
        unit=grade_unit(match.group("unit")),
        element=element_symbol(match.group("element")),
        width=width_value(match.group("width")) if with_width else None,
        width_unit=length_unit(match.group("wunit")) if with_width else None,
        is_true_width=is_true if with_width else None,
        width_note=note if with_width else None,
        hole_id=hole_id_near(sentence, relative),
    )


def _grade_span(hit: BlockMatch) -> Span:
    return hit.span("value").model_copy(update={"end": hit.span("element").end})


def _detect_block(document: Document, block: Block) -> list[GradeInterval]:
    found: list[GradeInterval] = []
    covered: list[Span] = []
    for pattern in (GRADE_FIRST, WIDTH_FIRST):
        for hit in find_in_block(block, pattern):
            if any(hit.span().overlaps(span) for span in covered):
                continue
            found.append(_interval(document, hit, with_width=True))
            covered.append(_grade_span(hit))
    for hit in find_in_block(block, GRADE_ONLY):
        if any(_grade_span(hit).overlaps(span) for span in covered) or _is_recovery(block, hit):
            continue
        found.append(_interval(document, hit, with_width=False))
    return found


RECOVERY = re.compile(r"recover(?:y|ies|ed|able)|payab|extraction|metallurg", re.IGNORECASE)


def _is_recovery(block: Block, hit: BlockMatch) -> bool:
    """'90% gold' in 'recoveries of 90% gold' is a recovery, not a grade."""
    start, end = hit.match.span()
    if hit.match.group("unit") != "%":
        return False
    return bool(RECOVERY.search(block.text[max(0, start - 60) : min(len(block.text), end + 40)]))


def detect(document: Document) -> list[GradeInterval]:
    found: list[GradeInterval] = []
    for block in document.blocks:
        found.extend(_detect_block(document, block))
    return sorted(found, key=lambda fact: fact.span.start)
