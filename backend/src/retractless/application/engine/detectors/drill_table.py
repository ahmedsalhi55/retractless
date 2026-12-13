"""Detector ``drill_table``: map table columns to hole ID, easting, northing, RL/elevation, dip,
azimuth, from, to, width/interval, depth, end of hole. Intercept rows become ``GradeInterval``s."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import (
    ELEMENT,
    GRADE_UNIT,
    element_symbol,
    grade_unit,
)
from retractless.application.engine.detectors.tables import number, row_spans
from retractless.domain.document import Block, Document
from retractless.domain.facts import DrillTableColumns, GradeInterval

COLUMN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in [
        (
            "hole_id",
            r"^(?:drill\s*)?hole(?:\s*(?:id|no\.?|number|#|name))?$|^hole_?id$|^bhid$|"
            r"^drill\s*hole$|^hole\s*id|^ddh$|^dh(?:\s*id)?$",
        ),
        (
            "end_of_hole",
            r"\beoh\b|end\s+of\s+hole|total\s+depth|^td\b|max(?:imum)?\s+depth|"
            r"final\s+depth|hole\s+depth|hole\s+length",
        ),
        ("easting", r"^east(?:ing)?\b|^x\b|\bmE\b|^m\s?E$|utm\s*e\b|utm\s*x\b|^e\s*\(m\)$|^e$"),
        ("northing", r"^north(?:ing)?\b|^y\b|\bmN\b|^m\s?N$|utm\s*n\b|utm\s*y\b|^n\s*\(m\)$|^n$"),
        (
            "elevation",
            r"^rl\b|\belev|elevation|^z\b|\bmRL\b|^m\s?Z$|^m\s?RL$|utm\s*z\b|collar\s+rl",
        ),
        ("dip", r"^dip\b|inclination|^incl\b"),
        ("azimuth", r"^azi|azimuth|^az\b|bearing"),
        ("from", r"^from\b"),
        ("to", r"^to\b"),
        ("width", r"width|interval|intercept|thickness|core\s+length|^length|^m$"),
        ("depth", r"depth"),
    ]
]
_ELEMENT = re.compile(ELEMENT)
_GRADE_UNIT = re.compile(rf"(?:^|[\s(])({GRADE_UNIT})(?:$|[\s)])", re.IGNORECASE)
_FEET = re.compile(r"\(ft\)|\bfeet\b|\bft\b", re.IGNORECASE)
CORE_COLUMNS = {
    "easting",
    "northing",
    "elevation",
    "dip",
    "azimuth",
    "from",
    "to",
    "width",
    "depth",
    "end_of_hole",
}


def table_columns(rows: list[list[str]]) -> dict[str, int]:
    """Columns from the header, including a second header row of units such as
    "m E / m N / m Z" under "Collar Location"."""
    columns = map_columns(rows[0])
    if len(rows) > 2 and not any(number(cell) is not None for cell in rows[1]):
        for name, index in map_columns(rows[1]).items():
            columns.setdefault(name, index)
    return columns


def map_columns(header: list[str]) -> dict[str, int]:
    mapped: dict[str, int] = {}
    for index, cell in enumerate(header):
        clean = cell.strip()
        for name, pattern in COLUMN_PATTERNS:
            if name not in mapped and pattern.search(clean):
                mapped[name] = index
                break
        else:
            if _ELEMENT.search(clean) and _GRADE_UNIT.search(clean):
                mapped.setdefault("grade", index)
    return mapped


def is_drill_table(columns: dict[str, int]) -> bool:
    return "hole_id" in columns or len(CORE_COLUMNS & set(columns)) >= 3


def _grade_columns(header: list[str]) -> list[tuple[int, str, str]]:
    found = []
    for index, cell in enumerate(header):
        element, unit = _ELEMENT.search(cell), _GRADE_UNIT.search(cell)
        if element and unit:
            found.append((index, element_symbol(element.group(0)), grade_unit(unit.group(1))))
    return found


def _row_width(row: list[str], columns: dict[str, int]) -> float | None:
    if "width" in columns and columns["width"] < len(row):
        return number(row[columns["width"]])
    if "from" in columns and "to" in columns and max(columns["from"], columns["to"]) < len(row):
        start, end = number(row[columns["from"]]), number(row[columns["to"]])
        if start is not None and end is not None:
            return round(end - start, 3)
    return None


def _intervals(document: Document, block: Block, columns: dict[str, int]) -> list[GradeInterval]:
    rows = block.table or []
    header = rows[0]
    unit = (
        "ft" if any(_FEET.search(header[i]) for i in columns.values() if i < len(header)) else "m"
    )
    intervals: list[GradeInterval] = []
    hole_col = columns.get("hole_id", 0)
    for row, span in zip(rows[1:], row_spans(block)[1:], strict=False):
        width = _row_width(row, columns)
        for index, element, g_unit in _grade_columns(header):
            value = number(row[index]) if index < len(row) else None
            if value is None:
                continue
            intervals.append(
                GradeInterval(
                    span=span,
                    text=document.text[span.start : span.end],
                    value=value,
                    unit=g_unit,
                    element=element,
                    width=width,
                    width_unit=unit if width is not None else None,
                    hole_id=row[hole_col] if hole_col < len(row) and row[hole_col] else None,
                    source="table",
                )
            )
    return intervals


def detect(document: Document) -> tuple[list[DrillTableColumns], list[GradeInterval]]:
    tables: list[DrillTableColumns] = []
    intervals: list[GradeInterval] = []
    for block in document.blocks:
        if block.kind != "table" or not block.table or len(block.table) < 2:
            continue
        columns = table_columns(block.table)
        if not is_drill_table(columns):
            continue
        tables.append(
            DrillTableColumns(
                span=block.span,
                text=block.text,
                block_id=block.id,
                columns=sorted(columns, key=columns.__getitem__),
                header=block.table[0],
                row_count=len(block.table) - 1,
            )
        )
        intervals.extend(_intervals(document, block, columns))
    return tables, intervals
