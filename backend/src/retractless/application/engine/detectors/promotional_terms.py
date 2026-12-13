"""Detector ``promotional_terms``: world-class, spectacular, exceptional, bonanza, production
ready, game-changing, management estimate, "ore" (context-checked), single/double digit (AU)."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

PROMOTIONAL = {
    "world_class": r"\bworld[- ]class\b",
    "spectacular": r"\bspectacular\b",
    "exceptional": r"\bexceptional\b",
    "bonanza": r"\bbonanza\b",
    "production_ready": r"\bproduction[- ]ready\b",
    "game_changing": r"\bgame[- ]chang(?:ing|er)\b",
    "management_estimate": r"\bmanagement(?:'s|’s)?\s+estimates?\b",
}
VAGUE_DIGIT = {"single_double_digit": r"\b(?:single|double|triple)[- ]digit\b"}
# Not "Ore Reserve" (a JORC term), "ore sorting", or lab methods such as "ore grade AAS finish".
ORE = {
    "ore": r"\bore(?:s|body|bodies)?\b(?!\s+reserves?\b)(?!\s+sort)"
    r"(?![- ]grade\s+(?:\w+\s+){0,4}(?:AAS|ICP|AA|finish|analys|method|digestion|assay|fire|"
    r"four-acid))"
    # engineering idioms: "US$6.70/t ore", "per tonne of ore", "ore handling", "waste : ore"
    r"(?!\s+(?:handling|haulage|bins?|passes?|feeders?|stockpiles?)\b)"
}


_COST_BEFORE = re.compile(r"(?:/\s?t|per\s+tonne\s+of|waste\s*:)\s*(?:\w{1,3}\s+)?$", re.IGNORECASE)


def detect(document: Document) -> list[Phrase]:
    return (
        phrases(document, "promotional", PROMOTIONAL)
        + phrases(document, "vague_digit", VAGUE_DIGIT)
        + [
            p
            for p in phrases(document, "ore_term", ORE, re.IGNORECASE)
            if not _proper_name(document, p.span.end, p.text)
            and not _COST_BEFORE.search(document.text[max(0, p.span.start - 20) : p.span.start])
        ]
    )


def _proper_name(document: Document, end: int, text: str) -> bool:
    """'Ore Group', 'Ore Mining Inc.': a capitalized name, not the word ore."""
    return text[:1].isupper() and bool(re.match(r"\s+[A-Z][a-z]", document.text[end : end + 4]))
