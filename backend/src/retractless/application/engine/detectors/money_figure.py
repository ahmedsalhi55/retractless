"""Detector ``money_figure``: ``$1.2 billion``, ``US$450M``, ``C$``, ``A$`` with nearby context.

``context_kind`` is ``in_situ_value`` when the sentence talks about in-situ / in-the-ground /
gross value, ``price`` for per-unit prices (``US$1,800/oz``), ``economic`` for study economics.
"""

from __future__ import annotations

import re
from typing import Literal

from retractless.application.engine.detectors.common import (
    NUM,
    SP,
    find_in_blocks,
    sentence_text,
    to_float,
)
from retractless.domain.document import Document
from retractless.domain.facts import MoneyFigure

ContextKind = Literal["in_situ_value", "price", "economic", "other"]

_SCALES = {
    "billion": 1e9,
    "bn": 1e9,
    "b": 1e9,
    "million": 1e6,
    "mm": 1e6,
    "m": 1e6,
    "thousand": 1e3,
    "k": 1e3,
}
MONEY = re.compile(
    rf"(?P<cur>US\$|USD{SP}?\$?|C\$|CAD{SP}?\$?|CDN\$|A\$|AUD{SP}?\$?|AU\$|\$){SP}?(?P<amt>{NUM})"
    rf"(?:{SP}?(?P<scale>billion|million|thousand|bn|MM|B|M|k|K)(?![A-Za-z]))?"
    rf"(?P<per>{SP}?(?:/|per{SP}+){SP}?(?:oz|ounce|lb|pound|t|tonne|ton|dmt|wmt|kg|g)\b)?"
)
IN_SITU = re.compile(
    r"in[- ]situ\s+(?:value|worth)|in[- ]situ|in\s+the\s+ground|in-ground|gross\s+(?:metal\s+|"
    r"in[- ]situ\s+)?value|contained\s+(?:metal\s+)?value|metal\s+value|rock\s+value|value\s+of\s+"
    r"(?:the\s+)?(?:contained\s+)?(?:gold|silver|copper|metal|ounces|resource|deposit|"
    r"mineralization|mineralisation)|\bworth\b",
    re.IGNORECASE,
)
ECONOMIC = re.compile(
    r"\bNPV|\bIRR\b|capex|capital|opex|operating\s+cost|cash\s+flow|revenue|EBITDA|after[- ]tax|"
    r"pre[- ]tax|AISC|payback|financing|placement|raise|budget|funding",
    re.IGNORECASE,
)


def _context(sentence: str, per: str | None) -> tuple[ContextKind, str | None]:
    if match := IN_SITU.search(sentence):
        return "in_situ_value", match.group(0)
    if per:
        return "price", per.strip()
    if match := ECONOMIC.search(sentence):
        return "economic", match.group(0)
    return "other", None


def detect(document: Document) -> list[MoneyFigure]:
    found: list[MoneyFigure] = []
    for hit in find_in_blocks(document, MONEY):
        match = hit.match
        _, sentence = sentence_text(document, hit.block, hit.span().start)
        kind, context = _context(sentence, match.group("per"))
        scale = _SCALES.get((match.group("scale") or "").lower(), 1.0)
        found.append(
            MoneyFigure(
                span=hit.span(),
                text=match.group(0),
                amount=to_float(match.group("amt")) * scale,
                currency=match.group("cur").replace(" ", ""),
                context=context,
                context_kind=kind,
            )
        )
    return found
