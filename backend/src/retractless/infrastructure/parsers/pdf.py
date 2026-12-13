"""PDF parser (M7): pdfplumber words with font name/size/colour -> blocks with styles and pages.

Lines are grouped into paragraphs by vertical gap and style changes. Ruled tables are extracted
with ``find_tables`` and placed in reading order. Headings are lines clearly larger than body text;
small text at the bottom of a page is marked as a footnote.
"""

from __future__ import annotations

import io
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import pdfplumber

from retractless.application.ports import UnsupportedFormatError
from retractless.domain.document import BlockKind, Document, Style
from retractless.infrastructure.parsers.builder import DocumentBuilder

_SUBSET = re.compile(r"^[A-Z]{6}\+")
_CAPTION = re.compile(r"^(?:figure|fig\.|photo|plate|image)\s*\d", re.IGNORECASE)
LINE_TOLERANCE = 2.0


@dataclass
class _Line:
    words: list[dict[str, Any]]
    top: float
    bottom: float

    @property
    def text(self) -> str:
        return " ".join(str(w["text"]) for w in sorted(self.words, key=lambda w: w["x0"]))

    def style_key(self) -> tuple[str, float, str]:
        font, size, color = _dominant(self.words)
        return font, round(size * 2) / 2, color


@dataclass
class _Item:
    top: float
    page: int
    lines: list[_Line] = field(default_factory=list)
    table: list[list[str]] | None = None


def _font(word: dict[str, Any]) -> str:
    return _SUBSET.sub("", str(word.get("fontname", "")))


def _color(word: dict[str, Any]) -> str:
    value = word.get("non_stroking_color")
    if not value or not isinstance(value, (list, tuple)):
        return "auto"
    components = [float(v) for v in value]
    if len(components) == 1:
        components = components * 3
    if len(components) == 4:  # CMYK -> RGB
        c, m, y, k = components
        components = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    hex_value = "".join(f"{round(min(max(v, 0), 1) * 255):02X}" for v in components[:3])
    return "auto" if hex_value == "000000" else hex_value


def _dominant(words: list[dict[str, Any]]) -> tuple[str, float, str]:
    weights: Counter[tuple[str, float, str]] = Counter()
    for word in words:
        weights[(_font(word), float(word.get("size", 0.0)), _color(word))] += len(str(word["text"]))
    return weights.most_common(1)[0][0]


def _lines(words: list[dict[str, Any]]) -> list[_Line]:
    lines: list[_Line] = []
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(word["top"] - lines[-1].top) <= LINE_TOLERANCE:
            lines[-1].words.append(word)
            lines[-1].bottom = max(lines[-1].bottom, word["bottom"])
        else:
            lines.append(_Line([word], word["top"], word["bottom"]))
    return lines


def _paragraphs(lines: list[_Line], page: int) -> list[_Item]:
    items: list[_Item] = []
    for line in lines:
        previous = items[-1].lines[-1] if items and items[-1].lines else None
        height = (previous.bottom - previous.top) if previous else 0
        same_style = previous is not None and previous.style_key() == line.style_key()
        close = previous is not None and line.top - previous.bottom <= max(height * 0.8, 2.0)
        if previous is not None and same_style and close:
            items[-1].lines.append(line)
        else:
            items.append(_Item(top=line.top, page=page, lines=[line]))
    return items


def _inside(word: dict[str, Any], boxes: list[tuple[float, float, float, float]]) -> bool:
    x = (word["x0"] + word["x1"]) / 2
    y = (word["top"] + word["bottom"]) / 2
    return any(x0 <= x <= x1 and top <= y <= bottom for x0, top, x1, bottom in boxes)


def _page_items(page: Any, number: int) -> list[_Item]:
    tables = page.find_tables()
    boxes = [tuple(t.bbox) for t in tables]
    words = page.extract_words(extra_attrs=["fontname", "size", "non_stroking_color"])
    words = [w for w in words if not _inside(w, boxes)]
    items = _paragraphs(_lines(words), number)
    for table in tables:
        rows = [[(cell or "").strip() for cell in row] for row in table.extract()]
        items.append(_Item(top=float(table.bbox[1]), page=number, table=rows))
    return sorted(items, key=lambda item: item.top)


def _style(item: _Item, body_size: float, page_height: float) -> tuple[BlockKind, Style]:
    words = [w for line in item.lines for w in line.words]
    font, size, color = _dominant(words)
    lowered = font.lower()
    bold = any(k in lowered for k in ("bold", "black", "heavy", "semibold"))
    italic = "italic" in lowered or "oblique" in lowered
    level = 1 if size >= body_size + 6 else 2 if size >= body_size + 2 else 0
    text = " ".join(line.text for line in item.lines)
    kind: BlockKind = "heading" if level else "paragraph"
    if not level and size <= body_size - 2 and item.top > page_height * 0.85:
        kind = "footnote"
    elif not level and _CAPTION.match(text):
        kind = "caption"
    style = Style(
        font_name=font or None,
        font_size=round(size, 2),
        bold=bold,
        italic=italic,
        color=color,
        heading_level=level,
        page=item.page,
    )
    return kind, style


def parse_pdf(data: bytes) -> Document:
    builder = DocumentBuilder("pdf", has_style_info=True)
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        pages = [(page, _page_items(page, i + 1)) for i, page in enumerate(pdf.pages)]
        sizes = [
            float(w["size"])
            for _, items in pages
            for item in items
            for line in item.lines
            for w in line.words
            for _ in str(w["text"])
        ]
        body = statistics.median(sizes) if sizes else 11.0
        for page, items in pages:
            for item in items:
                if item.table is not None:
                    builder.add_table(item.table, Style(page=item.page, heading_level=0))
                    continue
                kind, style = _style(item, body, float(page.height))
                builder.add(kind, " ".join(line.text for line in item.lines), style)
    return builder.build()


class PdfParser:
    def supports(self, filename: str) -> bool:
        return filename.lower().endswith(".pdf")

    def parse(self, data: bytes, filename: str) -> Document:
        if not self.supports(filename):
            raise UnsupportedFormatError(filename)
        return parse_pdf(data)
