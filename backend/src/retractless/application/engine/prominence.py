"""Proximity and equal-prominence comparisons for STYLE checks (spec 11.4)."""

from __future__ import annotations

from typing import Literal

from retractless.domain.document import Block, Document

Placement = Literal["anywhere", "same_block", "same_or_next", "adjacent"]
NO_STYLE_MESSAGE = "Paste/upload the original .docx or .pdf to check prominence."
FONT_TOLERANCE_PT = 0.5


def _differs(a: object, b: object) -> bool:
    return a is not None and b is not None and a != b


def prominence_differences(statement: Block, caution: Block) -> list[str]:
    """Reasons why ``caution`` is less prominent than the ``statement`` it qualifies."""
    s, c = statement.style, caution.style
    if s is None or c is None:
        return ["style information is missing"]
    problems: list[str] = []
    if caution.kind == "footnote":
        problems.append("the caution is a footnote")
    if (
        s.font_size is not None
        and c.font_size is not None
        and (abs(s.font_size - c.font_size) > FONT_TOLERANCE_PT)
    ):
        problems.append(f"font size {c.font_size:g} pt vs {s.font_size:g} pt")
    for label, a, b in (
        ("bold", s.bold, c.bold),
        ("italic", s.italic, c.italic),
        ("colour", s.color, c.color),
        ("font", s.font_name, c.font_name),
    ):
        if _differs(a, b):
            problems.append(f"{label} differs ({b} vs {a})")
    if (s.heading_level or 0) > 0 and (c.heading_level or 0) == 0:
        problems.append("the statement is a heading but the caution is not")
    return problems


def same_page(a: Block, b: Block) -> bool:
    pa = a.style.page if a.style else None
    pb = b.style.page if b.style else None
    return pa is None or pb is None or pa == pb


def is_proximate(
    document: Document, statement: Block, caution: Block, placement: Placement
) -> bool:
    if placement == "anywhere":
        return True
    i, j = document.block_index(statement.id), document.block_index(caution.id)
    if placement == "same_block":
        return i == j
    if placement == "same_or_next":
        return j in (i, i + 1) and same_page(statement, caution)
    return abs(i - j) <= 1 and same_page(statement, caution)
