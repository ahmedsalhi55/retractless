"""Detector ``adjacent_property``: adjacent, neighbouring/neighboring, nearby, along strike,
contiguous, "next to <other company>"."""

from __future__ import annotations

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

TERMS = {
    "adjacent": r"\badjacent\b|\badjoining\b|\bbordering\b",
    "neighbouring": r"\bneighbou?ring\b|\bneighbou?r(?:s)?\b",
    "nearby": r"\bnearby\b",
    "along_strike": r"\balong\s+strike\b",
    "contiguous": r"\bcontiguous\b",
    "next_to": r"(?-i:\bnext\s+to\s+[A-Z][\w&.'’-]+)",
}


def detect(document: Document) -> list[Phrase]:
    return phrases(document, "adjacent_property", TERMS)
