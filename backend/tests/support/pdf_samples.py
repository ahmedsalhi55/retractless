"""Builds real PDF files in memory (reportlab) for parser and prominence tests."""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Flowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


@dataclass
class PdfPara:
    text: str
    size: float = 11
    font: str = "Helvetica"
    color: str = "#000000"
    page_break_before: bool = False


@dataclass
class PdfTable:
    rows: list[list[str]] = field(default_factory=list)


def build_pdf(items: list[PdfPara | PdfTable]) -> bytes:
    flow: list[Flowable] = []
    for index, item in enumerate(items):
        if isinstance(item, PdfTable):
            table = Table(item.rows)
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ]
                )
            )
            flow += [table, Spacer(1, 14)]
            continue
        if item.page_break_before:
            flow.append(PageBreak())
        style = ParagraphStyle(
            f"p{index}",
            fontName=item.font,
            fontSize=item.size,
            leading=item.size * 1.25,
            textColor=colors.HexColor(item.color),
        )
        flow += [Paragraph(item.text, style), Spacer(1, item.size * 1.4)]
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4).build(flow)
    return buffer.getvalue()
