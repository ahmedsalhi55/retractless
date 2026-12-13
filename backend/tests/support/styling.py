"""Turn fixture text into a styled ``Document`` (like a .docx) for STYLE checks.

Every block gets Arial 11 pt body style (headings 16 pt bold). A paragraph may start with a
directive such as ``{size=8}``, ``{italic}``, ``{bold}``, ``{color=808080}`` or ``{page=2}``.
"""

from __future__ import annotations

import re

from retractless.domain.document import Document, Style
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.parsers.builder import DocumentBuilder

DIRECTIVE = re.compile(r"^\{([^}]*)\}\s*")


def _attributes(raw: str) -> dict[str, str]:
    attributes = {}
    for part in raw.split():
        key, _, value = part.partition("=")
        attributes[key] = value or "true"
    return attributes


def styled_document(text: str) -> Document:
    plain = parse_text(text)
    builder = DocumentBuilder("docx", has_style_info=True)
    for block in plain.blocks:
        match = DIRECTIVE.match(block.text)
        attrs = _attributes(match.group(1)) if match else {}
        body = block.text[match.end() :] if match else block.text
        level = block.style.heading_level if block.style and block.style.heading_level else 0
        style = Style(
            font_name="Arial",
            font_size=float(attrs.get("size", 16 if level else 11)),
            bold=attrs.get("bold") == "true" or bool(level),
            italic=attrs.get("italic") == "true",
            color=attrs.get("color", "auto"),
            heading_level=level,
            page=int(attrs.get("page", 1)),
        )
        if block.kind == "table" and block.table:
            builder.add_table(block.table, style)
        else:
            builder.add(block.kind, body, style)
    return builder.build()
