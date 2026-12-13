"""Detector ``exploration_target``: "exploration target", "target of X to Y Mt", "potential of",
and ranges such as ``X–Y Mt at A–B g/t``."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import (
    ELEMENT,
    GRADE_UNIT,
    NUM,
    RANGE_SEP,
    SP,
    block_sentences,
    element_symbol,
    grade_unit,
    phrases,
    to_float,
    tonnes_value,
)
from retractless.domain.document import Document, Span
from retractless.domain.facts import ExplorationTargetFigure, Phrase

TERMS = {
    "exploration_target": r"\bexploration\s+targets?\b",
    "target_range": rf"\b(?:target|potential)\s+(?:of|for)\s+(?:between\s+)?{NUM}{RANGE_SEP}{NUM}"
    rf"{SP}?(?:Mt|million\s+tonnes|kt|Bt|Gt)\b",
}
_TONNE_UNIT = r"(?P<tu>Mt|million\s+tonnes|million\s+tons|kt|Bt|Gt|tonnes)"
TONNE_RANGE = re.compile(
    rf"(?P<tlo>{NUM}){SP}?(?:Mt|kt)?{RANGE_SEP}(?P<thi>{NUM}){SP}?{_TONNE_UNIT}\b"
)
TONNE_SINGLE = re.compile(rf"(?P<t>{NUM}){SP}?{_TONNE_UNIT}\b")
GRADE_RANGE = re.compile(
    rf"(?P<glo>{NUM}){SP}?(?:{GRADE_UNIT})?{RANGE_SEP}(?P<ghi>{NUM}){SP}?(?P<gu>{GRADE_UNIT})"
    rf"(?:{SP}?(?P<el>{ELEMENT}))?"
)
GRADE_SINGLE = re.compile(rf"(?P<g>{NUM}){SP}?(?P<gu>{GRADE_UNIT})(?:{SP}?(?P<el>{ELEMENT}))?")


def _figure(document: Document, span: Span) -> ExplorationTargetFigure | None:
    text = document.text[span.start : span.end]
    t_range, t_single = TONNE_RANGE.search(text), TONNE_SINGLE.search(text)
    g_range, g_single = GRADE_RANGE.search(text), GRADE_SINGLE.search(text)
    if not (t_range or t_single or g_range or g_single):
        return None
    t_lo = t_hi = g_lo = g_hi = None
    if t_range:
        t_lo = tonnes_value(t_range.group("tlo"), t_range.group("tu"))
        t_hi = tonnes_value(t_range.group("thi"), t_range.group("tu"))
    elif t_single:
        t_lo = tonnes_value(t_single.group("t"), t_single.group("tu"))
    grade = g_range or g_single
    if g_range:
        g_lo, g_hi = to_float(g_range.group("glo")), to_float(g_range.group("ghi"))
    elif g_single:
        g_lo = to_float(g_single.group("g"))
    return ExplorationTargetFigure(
        span=span,
        text=text,
        tonnes_low=t_lo,
        tonnes_high=t_hi,
        grade_low=g_lo,
        grade_high=g_hi,
        grade_unit=grade_unit(grade.group("gu")) if grade else None,
        element=element_symbol(grade.group("el")) if grade and grade.group("el") else None,
    )


def detect_phrases(document: Document) -> list[Phrase]:
    return phrases(document, "exploration_target", TERMS)


def detect(document: Document) -> list[ExplorationTargetFigure]:
    """One figure per sentence that mentions an exploration target and gives numbers."""
    mentions = detect_phrases(document)
    figures: list[ExplorationTargetFigure] = []
    seen: set[int] = set()
    for block in document.blocks:
        for sentence in block_sentences(block):
            if sentence.start in seen or not any(sentence.contains(m.span) for m in mentions):
                continue
            seen.add(sentence.start)
            if figure := _figure(document, sentence):
                figures.append(figure)
    return figures
