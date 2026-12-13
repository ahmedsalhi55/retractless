"""Helpers for table blocks: row spans and numeric cells."""

from __future__ import annotations

import re

from retractless.domain.document import Block, Span

_NUMBER = re.compile(r"^[<>~≈]?\s*(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?|-?\.\d+)\s*$")


def row_spans(block: Block) -> list[Span]:
    """Span of each table row; table block text is rows joined by newlines."""
    spans: list[Span] = []
    position = block.start
    for line in block.text.split("\n"):
        spans.append(Span(start=position, end=position + len(line)))
        position += len(line) + 1
    return spans


def number(cell: str) -> float | None:
    match = _NUMBER.match(cell.strip())
    return float(match.group(1).replace(",", "")) if match else None


def column_index(header: list[str], pattern: re.Pattern[str]) -> int | None:
    for index, cell in enumerate(header):
        if pattern.search(cell):
            return index
    return None
