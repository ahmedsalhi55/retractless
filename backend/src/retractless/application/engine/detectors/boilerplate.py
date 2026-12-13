"""Detector ``boilerplate``: standard legal text that is not disclosure in its own right.

Forward-looking-statement sections, exchange disclaimers and the ASX "not aware of any new
information" / LR 5.19.2 confirmations. Words found only there (``management estimates``,
``cash flow``, ``production targets``) must not trigger content rules or fail a check.
"""

from __future__ import annotations

import re

from retractless.application.engine.sentences import sentence_spans
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import Phrase

# Only legal headings: "Cautionary Note Regarding Historical Estimates" introduces disclosure.
_HEADING = re.compile(r"forward[- ]looking|disclaimer|safe\s+harbou?r", re.IGNORECASE)
_FLS = re.compile(r"forward[- ]looking", re.IGNORECASE)
_FLS_LANGUAGE = re.compile(
    r"\brisks?\b|uncertaint|undue\s+reliance|actual\s+(?:results|events)|no\s+assurance|"
    r"differ\s+materially|except\s+as\s+required\s+by\s+(?:applicable\s+)?law",
    re.IGNORECASE,
)
# Confirmations, disclaimers and stray forward-looking sentences can share a paragraph with real
# figures ("The Exploration Target of 20-30 Mt ... was first reported on ... The Company confirms
# that it is not aware of any new information"), so only their own sentences are boilerplate. A
# whole paragraph is boilerplate only when it opens as legal text.
_SENTENCE = {
    "forward_looking": re.compile(
        r"undue\s+reliance|forward[- ]looking\s+(?:statements?|information)[^.]{0,200}"
        r"(?:risks?|uncertaint|differ\s+materially|no\s+assurance)",
        re.IGNORECASE,
    ),
    "exchange_disclaimer": re.compile(
        r"neither\s+(?:the\s+)?(?:TSX|TSXV|CSE|Canadian\s+Securities\s+Exchange)[^.]{0,80}"
        r"(?:accepts?|responsibility)|regulation\s+services\s+provider",
        re.IGNORECASE,
    ),
    "previously_reported": re.compile(
        r"not\s+aware\s+of\s+any\s+new\s+information\s+or\s+data|listing\s+rule\s+5\.19\.2|"
        r"continue\s+to\s+apply\s+and\s+(?:have\s+)?not\s+materially\s+changed",
        re.IGNORECASE,
    ),
}
_LEGAL_OPENING = re.compile(r"undue\s+reliance|^\s*(?:such|these)\s+statements", re.IGNORECASE)
_SECTION_CONTINUES = 150  # a long paragraph after a forward-looking heading stays in the section


def _heading_like(block: Block) -> bool:
    text = block.text.strip()
    return block.kind == "heading" or (len(text) <= 120 and not text.endswith((".", ";", ":")))


def _kind(block: Block) -> str | None:
    """'forward_looking' when the paragraph opens as legal text and keeps to it."""
    sentences = sentence_spans(block.text, 0)
    first = block.text[sentences[0].start : sentences[0].end] if sentences else block.text
    opens_legal = bool(_FLS.search(first) or _LEGAL_OPENING.search(first))
    if opens_legal and _FLS_LANGUAGE.search(block.text):
        return "forward_looking"
    return None


def _sentences(block: Block) -> list[Phrase]:
    found = []
    for span in sentence_spans(block.text, block.start):
        text = block.text[span.start - block.start : span.end - block.start]
        for kind, pattern in _SENTENCE.items():
            if pattern.search(text):
                found.append(_phrase(span, text, kind))
                break
    return found


def detect(document: Document) -> list[Phrase]:
    found: list[Phrase] = []
    in_section = False
    for block in document.blocks:
        if _heading_like(block):
            in_section = bool(_HEADING.search(block.text))
            if in_section:
                found.append(_phrase(block.span, block.text, "forward_looking"))
            continue
        kind = _kind(block)
        if kind is None and in_section and len(block.text) >= _SECTION_CONTINUES:
            kind = "forward_looking"
        if kind is not None:
            found.append(_phrase(block.span, block.text, kind))
        else:
            in_section = False
            found += _sentences(block)
    return found


def _phrase(span: Span, text: str, kind: str) -> Phrase:
    return Phrase(span=span, text=text[:80], category="boilerplate", term=kind)
