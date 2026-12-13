"""Plain-text and Markdown parser (M1). Pasted text has no style info except heading levels."""

from __future__ import annotations

import re
from collections.abc import Iterator

from retractless.application.ports import UnsupportedFormatError
from retractless.domain.document import BlockKind, Document, Style
from retractless.infrastructure.parsers.builder import DocumentBuilder, normalize_text

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_LIST = re.compile(r"^\s*(?:[-*+•▪●]|\d{1,3}[.)])\s+(.+)$")
_FOOTNOTE = re.compile(r"^\[\^?\w+\]:?\s+(.+)$")
_CAPTION = re.compile(r"^(?:figure|fig\.|photo|plate|image)\s*\d*[a-z]?\s*[:.–-]", re.IGNORECASE)
_TABLE_RULE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")
_EMPHASIS = re.compile(r"(\*\*|__)(.+?)\1")

EXTENSIONS = (".txt", ".md", ".markdown", ".text")


def _is_pipe_row(line: str) -> bool:
    return line.count("|") >= 2


def _is_tab_row(line: str) -> bool:
    return "\t" in line.strip("\t") and len(line.split("\t")) >= 2


def _split_row(line: str) -> list[str]:
    if _is_pipe_row(line):
        return [cell.strip() for cell in line.strip().strip("|").split("|")]
    return [cell.strip() for cell in line.split("\t")]


def _groups(lines: list[str]) -> Iterator[list[str]]:
    """Yield runs of consecutive non-blank lines (paragraph candidates)."""
    group: list[str] = []
    for line in lines:
        if line.strip():
            group.append(line)
        elif group:
            yield group
            group = []
    if group:
        yield group


def _plain(text: str) -> str:
    return _EMPHASIS.sub(r"\2", text)


class _TextAssembler:
    def __init__(self, builder: DocumentBuilder) -> None:
        self._builder = builder
        self._paragraph: list[str] = []
        self._table: list[list[str]] = []

    def flush(self) -> None:
        if self._paragraph:
            text = " ".join(part.strip() for part in self._paragraph)
            kind: BlockKind = "caption" if _CAPTION.match(text) else "paragraph"
            self._builder.add(kind, _plain(text))
            self._paragraph = []
        if self._table:
            self._builder.add_table(self._table)
            self._table = []

    def line(self, line: str, table_mode: bool) -> None:
        if table_mode:
            if _TABLE_RULE.match(line.strip()):
                return
            if self._paragraph:
                self.flush()
            self._table.append([_plain(c) for c in _split_row(line)])
            return
        if self._table:
            self.flush()
        if heading := _HEADING.match(line):
            self.flush()
            level = len(heading.group(1))
            self._builder.add("heading", _plain(heading.group(2)), Style(heading_level=level))
        elif item := _LIST.match(line):
            self.flush()
            self._builder.add("list_item", _plain(item.group(1)))
        elif note := _FOOTNOTE.match(line):
            self.flush()
            self._builder.add("footnote", _plain(note.group(1)))
        else:
            self._paragraph.append(line)


_SECTION_ROW = 120


def _table_lines(group: list[str]) -> set[int]:
    """Indexes of lines that belong to a pipe or tab table (needs >= 2 such lines in a row)."""
    flags = [_is_pipe_row(line) or _is_tab_row(line) for line in group]
    # A short one-cell line between two table rows is a section row of the same table
    # ("PL Deposit - Open Pit: cut-off grade 0.60 g/t Au").
    sections = [
        index
        for index in range(1, len(flags) - 1)
        if not flags[index]
        and flags[index - 1]
        and flags[index + 1]
        and len(group[index]) <= _SECTION_ROW
    ]
    for index in sections:
        flags[index] = True
    keep: set[int] = set()
    for index, flag in enumerate(flags):
        neighbour = (index > 0 and flags[index - 1]) or (
            index + 1 < len(flags) and flags[index + 1]
        )
        if flag and neighbour:
            keep.add(index)
    return keep


def _next_content(lines: list[str], index: int) -> str:
    for line in lines[index + 1 :]:
        if line.strip():
            return line
    return ""


def repair_pasted_tables(lines: list[str]) -> list[str]:
    """Tables copied from web pages often have blank lines between rows and rows split where a
    merged cell was. Drop blank lines inside a tab table and re-join split rows."""
    out: list[str] = []
    for index, line in enumerate(lines):
        previous = out[-1] if out else ""
        in_table = _is_tab_row(previous)
        if not line.strip() and "\t" not in line:
            if in_table and _is_tab_row(_next_content(lines, index)):
                continue  # blank line between two table rows
            out.append(line)
        elif in_table and line.startswith("\t") and (previous.endswith("\t") or not line.strip()):
            out[-1] = previous + line  # continuation of a row split at an empty merged cell
        else:
            out.append(line)
    return out


def parse_text(text: str) -> Document:
    """Parse pasted text or Markdown into blocks. ``has_style_info`` is always False."""
    builder = DocumentBuilder("text", has_style_info=False)
    assembler = _TextAssembler(builder)
    for group in _groups(repair_pasted_tables(normalize_text(text).split("\n"))):
        table_lines = _table_lines(group)
        for index, line in enumerate(group):
            assembler.line(line, index in table_lines)
        assembler.flush()
    return builder.build()


class TextParser:
    """``DocumentParser`` adapter for .txt / .md files."""

    def supports(self, filename: str) -> bool:
        return filename.lower().endswith(EXTENSIONS)

    def parse(self, data: bytes, filename: str) -> Document:
        if not self.supports(filename):
            raise UnsupportedFormatError(filename)
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
        return parse_text(text)
