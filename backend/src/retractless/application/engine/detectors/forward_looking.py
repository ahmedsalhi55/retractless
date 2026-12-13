"""Detector ``forward_looking``: will, expects, anticipates, plans, intends, targets, estimates,
forecast, "forward-looking"."""

from __future__ import annotations

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

TERMS = {
    "forward_looking_statement": r"forward[- ]looking",
    "will": r"\bwill\b",
    "expects": r"\bexpect(?:s|ed|ing)?\b",
    "anticipates": r"\banticipat(?:es?|ed|ing)\b",
    "plans": r"\bplans?\s+to\b|\bplanned\b|\bplanning\s+to\b",
    "intends": r"\bintend(?:s|ed)?\b",
    "targets": r"\btarget(?:s|ed|ing)\s+(?:to|a|an|the|production|first|commercial|completion)\b",
    "estimates": r"(?<!resource )(?<!historical )\bestimates?\s+(?:that|to)\b|\bis\s+estimated\s+to\b",
    "forecast": r"\bforecast(?:s|ed|ing)?\b|\bprojected\b|\bscheduled\s+to\b",
}


def detect(document: Document) -> list[Phrase]:
    return phrases(document, "forward_looking", TERMS)
