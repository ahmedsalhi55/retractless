"""Word (.docx) parser (M1): blocks in reading order with resolved font, emphasis and headings."""

from __future__ import annotations

import io
import re
from collections.abc import Iterator
from typing import Any

import docx
from docx.oxml.ns import qn

from retractless.application.ports import UnsupportedFormatError
from retractless.domain.document import BlockKind, Document, Style
from retractless.infrastructure.parsers.builder import DocumentBuilder

_HEADING_STYLE = re.compile(r"^heading\s*(\d)$", re.IGNORECASE)
_AUTO_COLORS = {None, "000000", "auto"}


def _style_chain(style: Any) -> Iterator[Any]:
    while style is not None:
        yield style
        style = style.base_style


class _Defaults:
    """Document-wide run defaults from ``w:docDefaults`` (font size in points)."""

    def __init__(self, document: Any) -> None:
        rpr = document.styles.element.find(qn("w:docDefaults"))
        self.size: float | None = None
        self.name: str | None = None
        if rpr is None:
            return
        size = rpr.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}/{qn('w:sz')}")
        if size is not None:
            self.size = int(size.get(qn("w:val"))) / 2
        fonts = rpr.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}/{qn('w:rFonts')}")
        if fonts is not None:
            self.name = fonts.get(qn("w:ascii"))


def _resolve(run: Any, paragraph: Any, getter: Any) -> Any:
    value = getter(run.font)
    if value is not None:
        return value
    for chain in (_style_chain(run.style), _style_chain(paragraph.style)):
        for style in chain:
            value = getter(style.font)
            if value is not None:
                return value
    return None


def _color(font: Any) -> str | None:
    try:
        rgb = font.color.rgb
    except (AttributeError, ValueError):
        return None
    return None if rgb is None else str(rgb)


def _run_style(run: Any, paragraph: Any, defaults: _Defaults, level: int) -> Style:
    size = _resolve(run, paragraph, lambda f: f.size)
    color = _resolve(run, paragraph, _color)
    return Style(
        font_name=_resolve(run, paragraph, lambda f: f.name) or defaults.name,
        font_size=size.pt if size is not None else defaults.size,
        bold=bool(_resolve(run, paragraph, lambda f: f.bold)),
        italic=bool(_resolve(run, paragraph, lambda f: f.italic)),
        color="auto" if color in _AUTO_COLORS else color,
        heading_level=level,
    )


def _heading_level(paragraph: Any) -> int:
    name = (paragraph.style.name or "") if paragraph.style is not None else ""
    if name.lower() == "title":
        return 1
    match = _HEADING_STYLE.match(name)
    return int(match.group(1)) if match else 0


def _kind(paragraph: Any, level: int) -> BlockKind:
    name = ((paragraph.style.name or "") if paragraph.style is not None else "").lower()
    if level:
        return "heading"
    if "caption" in name:
        return "caption"
    if "footnote" in name:
        return "footnote"
    if "list" in name or paragraph._p.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None:
        return "list_item"
    return "paragraph"


def _paragraph_style(paragraph: Any, defaults: _Defaults, level: int, page: int | None) -> Style:
    runs = [run for run in paragraph.runs if run.text.strip()]
    if not runs:
        return Style(heading_level=level, page=page)
    dominant = max(runs, key=lambda run: len(run.text))
    return _run_style(dominant, paragraph, defaults, level).model_copy(update={"page": page})


class _PageCounter:
    """Approximate page numbers from rendered page-break markers (None if the file has none)."""

    def __init__(self, document: Any) -> None:
        body = document.element.body
        rendered = body.findall(f".//{qn('w:lastRenderedPageBreak')}")
        hard = [b for b in body.iter(qn("w:br")) if b.get(qn("w:type")) == "page"]
        self._markers = {qn("w:lastRenderedPageBreak")} if rendered else {qn("w:br")}
        self.enabled = bool(rendered or hard)
        self.page = 1

    def _is_marker(self, element: Any) -> bool:
        if element.tag not in self._markers:
            return False
        return bool(element.tag != qn("w:br") or element.get(qn("w:type")) == "page")

    def page_for(self, xml: Any) -> int | None:
        if not self.enabled:
            return None
        assigned: int | None = None
        for element in xml.iter():
            if element.tag == qn("w:t") and (element.text or "").strip():
                assigned = assigned or self.page
            elif self._is_marker(element):
                self.page += 1
        return assigned if assigned is not None else self.page


def _table_rows(table: Any) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if id(cell._tc) in seen:
                continue
            seen.add(id(cell._tc))
            cells.append(cell.text.strip())
        rows.append(cells)
    return rows


def _table_style(table: Any, defaults: _Defaults, page: int | None) -> Style | None:
    for row in table.rows[1:] or table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                if paragraph.text.strip():
                    return _paragraph_style(paragraph, defaults, 0, page)
    return None


def parse_docx(data: bytes) -> Document:
    document = docx.Document(io.BytesIO(data))
    defaults = _Defaults(document)
    pages = _PageCounter(document)
    builder = DocumentBuilder("docx", has_style_info=True)
    for item in document.iter_inner_content():
        page = pages.page_for(item._element)
        if isinstance(item, docx.table.Table):
            builder.add_table(_table_rows(item), _table_style(item, defaults, page))
            continue
        level = _heading_level(item)
        text = item.text.replace("\n", " ")
        builder.add(_kind(item, level), text, _paragraph_style(item, defaults, level, page))
    return builder.build()


class DocxParser:
    def supports(self, filename: str) -> bool:
        return filename.lower().endswith(".docx")

    def parse(self, data: bytes, filename: str) -> Document:
        if not self.supports(filename):
            raise UnsupportedFormatError(filename)
        return parse_docx(data)
