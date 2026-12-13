"""Detector ``resource_figure`` (tables): rows of resource/reserve tables become figures."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from retractless.application.engine.detectors.common import (
    CONTAINED_UNITS,
    ELEMENT,
    GRADE_UNIT,
    TONNAGE_UNITS,
    element_symbol,
    grade_unit,
)
from retractless.application.engine.detectors.resource_figure import (
    CATEGORY,
    RESERVE_CATEGORIES,
    category_of,
)
from retractless.application.engine.detectors.tables import number, row_spans
from retractless.domain.document import Block, Document
from retractless.domain.facts import ResourceFigure, ResourceKind

_ELEMENT = re.compile(ELEMENT)
_GRADE_UNIT = re.compile(rf"(?:^|[\s(])({GRADE_UNIT})(?:$|[\s)])", re.IGNORECASE)
_CONTAINED_UNIT = re.compile(
    r"\b(Moz|koz|oz|ounces|Mlbs?|Blb|lbs?|pounds|kt|Mt|tonnes|t)\b", re.IGNORECASE
)
_TONNAGE_HEADER = re.compile(r"tonn|\btons?\b|\bMt\b|\bkt\b|quantity|\(t\)", re.IGNORECASE)
_TONNAGE_UNIT = re.compile(r"\b(Mt|kt|Gt|million\s+tonnes|tonnes|t)\b", re.IGNORECASE)
_TOTAL = re.compile(r"\btotal\b|\bglobal\b|\bcombined\b", re.IGNORECASE)


@dataclass
class _Columns:
    category: int = 0
    tonnes: int | None = None
    tonnes_factor: float = 1.0
    grades: dict[str, tuple[int, str]] = field(default_factory=dict)  # element -> (col, unit)
    contained: dict[str, tuple[int, str, float]] = field(
        default_factory=dict
    )  # (col, base, factor)


_CURRENCY = re.compile(r"\b[A-Z]{1,3}\$|\$")


def _element_in(header: str) -> str | None:
    # "US$/oz" is a cost column, not sulphur ounces.
    match = _ELEMENT.search(_CURRENCY.sub(" ", header))
    return element_symbol(match.group(0)) if match else None


def _tonnage_factor(header: str) -> float:
    """Unit in parentheses wins: ``Tonnes (Mt)`` means million tonnes."""
    for part in [*re.findall(r"\(([^)]*)\)", header), header]:
        unit = _TONNAGE_UNIT.search(part)
        if unit:
            return TONNAGE_UNITS.get(re.sub(r"\s+", " ", unit.group(1).lower()), 1.0)
    return 1.0


def _classify_header(cell: str, columns: _Columns, index: int) -> None:
    element = _element_in(cell)
    grade = _GRADE_UNIT.search(cell)
    contained = _CONTAINED_UNIT.search(cell)
    if element and grade:
        columns.grades[element] = (index, grade_unit(grade.group(1)))
    elif element and contained:
        base, factor = CONTAINED_UNITS.get(contained.group(1).lower(), ("", 1.0))
        if base:
            columns.contained[element] = (index, base, factor)
    elif not element and _TONNAGE_HEADER.search(cell) and columns.tonnes is None:
        columns.tonnes, columns.tonnes_factor = index, _tonnage_factor(cell)


def _columns(rows: list[list[str]]) -> _Columns | None:
    columns = _Columns()
    for index, cell in enumerate(rows[0]):
        _classify_header(cell, columns, index)
    if not (columns.grades or columns.contained or columns.tonnes is not None):
        return None
    # A resource table has at least one real category row: "Total operating cost" alone is a
    # cost table.
    category = next(
        (
            i
            for i in range(len(rows[0]))
            if any(_label(row, i) not in (None, "total") for row in rows[1:])
        ),
        None,
    )
    if category is None:
        return None
    columns.category = category
    return columns


def _label(row: list[str], column: int) -> str | None:
    if column >= len(row):
        return None
    cell = row[column]
    match = CATEGORY.search(cell)
    if match:
        return category_of(match)
    return "total" if _TOTAL.search(cell) else None


def _align(row: list[str], width: int, label: int) -> list[str]:
    """'Total Inferred: | 45.43 | 0.84 ...' under 'Category | Material | Tonnes | Ni ...': the
    label spans the merged leading cells, so the numbers line up from the right."""
    if len(row) >= width or len(row) <= label + 1:
        return row
    return row[: label + 1] + [""] * (width - len(row)) + row[label + 1 :]


def _cell(row: list[str], column: int | None) -> float | None:
    text = _text(row, column)
    return number(text) if text is not None else None


def _text(row: list[str], column: int | None) -> str | None:
    """Cell text; rows may be shorter than the header row."""
    return row[column] if column is not None and column < len(row) else None


def _kind(category: str, context: str) -> ResourceKind:
    if category in RESERVE_CATEGORIES:
        return "reserve"
    if category != "total":
        return "resource"
    lowered = context.lower()
    return "reserve" if "reserve" in lowered and "resource" not in lowered else "resource"


def table_figures(document: Document, block: Block, context: str = "") -> list[ResourceFigure]:
    rows = block.table or []
    columns = _columns(rows) if len(rows) > 1 else None
    if columns is None:
        return []
    spans = row_spans(block)
    figures: list[ResourceFigure] = []
    elements = list(columns.grades) or list(columns.contained)
    width = len(rows[0])
    for raw, span in zip(rows[1:], spans[1:], strict=False):
        row = _align(raw, width, columns.category)
        category = _label(row, columns.category)
        if category is None:
            continue
        tonnes = _cell(row, columns.tonnes)
        for element in elements:
            grade_col = columns.grades.get(element)
            contained_col = columns.contained.get(element)
            contained = _cell(row, contained_col[0]) if contained_col else None
            figures.append(
                ResourceFigure(
                    span=span,
                    text=document.text[span.start : span.end],
                    category=category,
                    category_text=_text(row, columns.category) or "",
                    kind=_kind(category, context + " " + " ".join(rows[0])),
                    tonnes=tonnes * columns.tonnes_factor if tonnes is not None else None,
                    tonnes_text=_text(row, columns.tonnes),
                    grade=_cell(row, grade_col[0]) if grade_col else None,
                    grade_text=_text(row, grade_col[0]) if grade_col else None,
                    grade_unit=grade_col[1] if grade_col else None,
                    element=element,
                    contained=contained * contained_col[2]
                    if contained is not None and contained_col
                    else None,
                    contained_unit=contained_col[1] if contained_col else None,
                    contained_text=_text(row, contained_col[0]) if contained_col else None,
                    source="table",
                    block_id=block.id,
                )
            )
    return figures


def detect(document: Document) -> list[ResourceFigure]:
    figures: list[ResourceFigure] = []
    for index, block in enumerate(document.blocks):
        if block.kind == "table" and block.table:
            context = document.blocks[index - 1].text if index > 0 else ""
            figures.extend(table_figures(document, block, context))
    return figures
