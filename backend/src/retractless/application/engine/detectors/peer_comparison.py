"""Detector ``peer_comparison``: "compared to", "similar to", "peers", tables listing other
companies' deposits."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

TERMS = {
    "compared_to": r"\bcompared\s+(?:to|with)\b|\bin\s+comparison\s+(?:to|with)\b",
    "similar_to": r"\bsimilar\s+to\b|\bcomparable\s+(?:to|with)\b",
    "peers": r"\bpeers?\b|\bpeer\s+group\b|comparable\s+(?:deposits|projects|companies)",
    "benchmark": r"\bbenchmark(?:ed|ing)?\s+against\b|\branks?\s+among\b",
}
_PEER_HEADER = re.compile(r"\bcompany\b|\bpeer\b|\bticker\b|\bissuer\b|\bowner\b", re.IGNORECASE)
_COMPANY = re.compile(r"\b(?:Corp|Inc|Ltd|Limited|Mining|Resources|Metals|Minerals|plc)\b\.?")


def detect(document: Document) -> list[Phrase]:
    found = phrases(document, "peer_comparison", TERMS)
    for block in document.blocks:
        rows = block.table or []
        if len(rows) < 3:
            continue
        companies = sum(bool(_COMPANY.search(" ".join(row))) for row in rows[1:])
        if any(_PEER_HEADER.search(cell) for cell in rows[0]) or companies >= 2:
            found.append(
                Phrase(
                    span=block.span,
                    text=block.text[:200],
                    category="peer_comparison",
                    term="peer_table",
                )
            )
    return found
