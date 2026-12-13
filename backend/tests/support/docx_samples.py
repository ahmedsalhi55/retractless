"""Builds real .docx files in memory for parser and prominence tests."""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import docx
from docx.enum.text import WD_BREAK
from docx.shared import Pt, RGBColor


@dataclass
class Para:
    text: str
    style: str | None = None  # e.g. "Heading 1", "List Bullet", "Caption"
    size: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    color: str | None = None
    page_break_before: bool = False


@dataclass
class Table:
    rows: list[list[str]] = field(default_factory=list)


def build_docx(items: list[Para | Table], body_size: float = 11.0) -> bytes:
    document = docx.Document()
    document.styles["Normal"].font.size = Pt(body_size)
    for item in items:
        if isinstance(item, Table):
            table = document.add_table(rows=len(item.rows), cols=len(item.rows[0]))
            for r, row in enumerate(item.rows):
                for c, value in enumerate(row):
                    table.cell(r, c).text = value
            continue
        if item.page_break_before:
            document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        paragraph = document.add_paragraph(style=item.style)
        run = paragraph.add_run(item.text)
        if item.size is not None:
            run.font.size = Pt(item.size)
        if item.bold is not None:
            run.font.bold = item.bold
        if item.italic is not None:
            run.font.italic = item.italic
        if item.color is not None:
            run.font.color.rgb = RGBColor.from_string(item.color)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
