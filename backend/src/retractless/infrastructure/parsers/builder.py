"""Shared helper that assembles blocks into a ``Document`` with exact character offsets."""

from __future__ import annotations

import re
import unicodedata

from retractless.domain.document import Block, BlockKind, Document, SourceFormat, Style

BLOCK_SEPARATOR = "\n\n"
_SPACES = re.compile(r"[    ]+")


# "U₃O₈" -> "U3O8": formulas are matched with ASCII digits. One character for one, so the
# text keeps its length.
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def normalize_text(text: str) -> str:
    """NFC-normalize, unify line endings, ASCII subscript digits and collapse runs of spaces
    (tabs are kept)."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate(_SUBSCRIPTS)
    lines = [_SPACES.sub(" ", line).strip(" ") for line in text.split("\n")]
    return "\n".join(lines)


def table_to_text(rows: list[list[str]]) -> str:
    return "\n".join(
        "\t".join(cell.replace("\t", " ").replace("\n", " ") for cell in row) for row in rows
    )


class DocumentBuilder:
    """Appends blocks in reading order; ``build`` returns a validated ``Document``."""

    def __init__(self, source_format: SourceFormat, has_style_info: bool) -> None:
        self._format: SourceFormat = source_format
        self._has_style = has_style_info
        self._parts: list[str] = []
        self._blocks: list[Block] = []
        self._length = 0

    def add(
        self,
        kind: BlockKind,
        text: str,
        style: Style | None = None,
        table: list[list[str]] | None = None,
    ) -> None:
        text = normalize_text(text).strip("\n")
        if not text.strip():
            return
        if self._parts:
            self._parts.append(BLOCK_SEPARATOR)
            self._length += len(BLOCK_SEPARATOR)
        start = self._length
        self._parts.append(text)
        self._length += len(text)
        block_id = f"b{len(self._blocks)}"
        self._blocks.append(
            Block(
                id=block_id,
                kind=kind,
                text=text,
                start=start,
                end=self._length,
                style=style,
                table=table,
            )
        )

    def add_table(self, rows: list[list[str]], style: Style | None = None) -> None:
        clean = [[normalize_text(c).replace("\n", " ").strip() for c in row] for row in rows]
        clean = [row for row in clean if any(row)]
        if clean:
            self.add("table", table_to_text(clean), style=style, table=clean)

    def build(self) -> Document:
        return Document(
            text="".join(self._parts),
            blocks=list(self._blocks),
            source_format=self._format,
            has_style_info=self._has_style,
        )
