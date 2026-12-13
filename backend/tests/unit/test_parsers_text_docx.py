"""M1: text/markdown/docx parsers. Round-trip: every block's text equals text[start:end]."""

from __future__ import annotations

import pytest

from retractless.application.ports import UnsupportedFormatError
from retractless.domain.document import Document
from retractless.infrastructure.parsers import parse_bytes, parse_text, parser_for
from tests.support.docx_samples import Para, Table, build_docx

MARKDOWN = """\
# Acme Gold Intersects 12.4 g/t Au over 3.0 m

**Vancouver, BC** – Acme Gold Corp. is pleased to report results.

Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m (core length),
including 25.0 g/t Au over 1.0 m.

## Highlights

- 12.4 g/t Au over 3.0 m
* 1.25% Cu across 10.5 metres
1. Third item

| Hole ID | Easting | Northing | Dip |
|---------|---------|----------|-----|
| AB-25-01 | 512300 | 6123400 | -60 |

Figure 1: Drill core from hole AB-25-01.

[^1]: Widths are core lengths.
"""


def assert_round_trip(document: Document) -> None:
    for block in document.blocks:
        assert document.text[block.start : block.end] == block.text
    starts = [b.start for b in document.blocks]
    assert starts == sorted(starts)


def test_markdown_blocks_and_kinds() -> None:
    document = parse_text(MARKDOWN)
    assert_round_trip(document)
    kinds = [b.kind for b in document.blocks]
    assert kinds == [
        "heading",
        "paragraph",
        "paragraph",
        "heading",
        "list_item",
        "list_item",
        "list_item",
        "table",
        "caption",
        "footnote",
    ]
    assert document.blocks[0].text == "Acme Gold Intersects 12.4 g/t Au over 3.0 m"
    assert document.blocks[0].style is not None
    assert document.blocks[0].style.heading_level == 1
    assert document.blocks[1].text.startswith("Vancouver, BC – Acme")  # emphasis markers removed
    assert "(core length), including 25.0" in document.blocks[2].text  # soft wrap joined
    assert document.has_style_info is False


def test_markdown_table_cells() -> None:
    table = next(b for b in parse_text(MARKDOWN).blocks if b.kind == "table")
    assert table.table == [
        ["Hole ID", "Easting", "Northing", "Dip"],
        ["AB-25-01", "512300", "6123400", "-60"],
    ]
    assert table.text.split("\n")[1].split("\t")[0] == "AB-25-01"


def test_tab_separated_table_in_plain_text() -> None:
    document = parse_text(
        "Intercepts\n\nHole\tFrom\tTo\tAu g/t\nAB-1\t10\t13\t12.4\nAB-2\t5\t9\t1.1\n"
    )
    assert_round_trip(document)
    assert [b.kind for b in document.blocks] == ["paragraph", "table"]
    assert document.blocks[1].table is not None
    assert len(document.blocks[1].table) == 3


def test_plain_text_normalization() -> None:
    document = parse_text("Line one\r\nstill one  here.\r\n\r\n\r\nSecond   para.")
    assert [b.text for b in document.blocks] == ["Line one still one here.", "Second para."]
    assert_round_trip(document)


def test_empty_text() -> None:
    document = parse_text("   \n\n  ")
    assert document.blocks == []
    assert document.text == ""


@pytest.mark.parametrize(
    "text",
    ["a", "é géo. P.Geo.", "x\n\n\ny", "| a | b |\n| c | d |", "# H\n- i\n- j\npara", "\t\t\n1.\n"],
)
def test_round_trip_edge_cases(text: str) -> None:
    assert_round_trip(parse_text(text))


def test_docx_styles_headings_tables_pages() -> None:
    data = build_docx(
        [
            Para("Acme Announces PEA Results", style="Heading 1"),
            Para("The PEA shows an after-tax NPV of US$450M.", size=12, bold=True),
            Para("The PEA is preliminary in nature.", size=8, italic=True, color="808080"),
            Para("Next page body text.", page_break_before=True),
            Para("A list entry", style="List Bullet"),
            Table([["Hole", "From", "To"], ["AB-1", "10.0", "13.0"]]),
        ]
    )
    document = parse_bytes(data, "release.docx")
    assert_round_trip(document)
    assert document.has_style_info is True
    heading, body, caution, next_page, item, table = document.blocks
    assert heading.kind == "heading"
    assert heading.style is not None
    assert heading.style.heading_level == 1
    assert body.style is not None
    assert (body.style.font_size, body.style.bold, body.style.italic) == (12.0, True, False)
    assert caution.style is not None
    assert (caution.style.font_size, caution.style.italic, caution.style.color) == (
        8.0,
        True,
        "808080",
    )
    assert body.style.color == "auto"
    assert next_page.style is not None
    assert next_page.style.font_size == 11.0  # inherited from the Normal style
    assert (body.style.page, next_page.style.page) == (1, 2)
    assert item.kind == "list_item"
    assert table.kind == "table"
    assert table.table == [["Hole", "From", "To"], ["AB-1", "10.0", "13.0"]]


def test_docx_without_page_breaks_has_unknown_pages() -> None:
    document = parse_bytes(build_docx([Para("One."), Para("Two.")]), "a.docx")
    assert all(b.style is not None and b.style.page is None for b in document.blocks)


def test_parser_selection() -> None:
    assert type(parser_for("x.MD")).__name__ == "TextParser"
    assert type(parser_for("x.docx")).__name__ == "DocxParser"
    with pytest.raises(UnsupportedFormatError):
        parser_for("x.xls")
    with pytest.raises(UnsupportedFormatError):
        parse_bytes(b"", "deck.pptx")
