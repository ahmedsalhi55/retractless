"""Detector ``dates``: dates and effective dates (needed by CA-MR-05 and GEN-DT-01)."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import find_in_blocks
from retractless.domain.document import Document
from retractless.domain.facts import DateMention

_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
    r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
DATE = re.compile(
    rf"\b(?:{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH},?"
    rf"\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|{_MONTH}\s+\d{{4}}|Q[1-4]\s+\d{{4}})\b"
)
EFFECTIVE = re.compile(
    r"effective(?:\s+date)?(?:\s+(?:of|is|was|as\s+(?:of|at)))?\s*:?\s*(?:the\s+)?$|"
    r"\bas\s+(?:of|at)\s*$|"
    # "Mineral Resources Estimate (October 2026)", "MRE (effective 1 May 2026)"
    r"\b(?:estimates?|MRE|statement|resources?|reserves?)\s*[(\[]\s*$",
    re.IGNORECASE,
)


def detect(document: Document) -> list[DateMention]:
    found: list[DateMention] = []
    for hit in find_in_blocks(document, DATE):
        before = hit.block.text[max(0, hit.match.start() - 40) : hit.match.start()]
        kind = "effective" if EFFECTIVE.search(before) else "other"
        found.append(DateMention(span=hit.span(), text=hit.text(), kind=kind, date_text=hit.text()))
    return found
