"""M7: PDF parsing with font info, and STYLE (prominence / proximity) checks on real .docx/.pdf."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from retractless.application.check_document import CheckDocument
from retractless.application.engine.prominence import (
    NO_STYLE_MESSAGE,
    is_proximate,
    prominence_differences,
)
from retractless.application.questions import context_from_answers
from retractless.domain.document import Block, Style
from retractless.domain.findings import FindingStatus
from retractless.infrastructure.parsers import parse_bytes, parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository
from tests.support.docx_samples import Para, build_docx
from tests.support.pdf_samples import PdfPara, PdfTable, build_pdf

REPO = YamlRulePackRepository()
PEA = "The PEA outlines an after-tax NPV of US$450M and an IRR of 25%."
CAUTION = (
    "This PEA is preliminary. It uses inferred mineral resources, which are too speculative "
    "geologically to be categorized as mineral reserves. There is no certainty that the PEA "
    "results will be realized."
)
VISUAL = "Visual estimates show 5–10% chalcopyrite in hole AB-25-01."
VISUAL_CAUTION = (
    "Visual estimates of mineral abundance are no substitute for laboratory analysis "
    "and do not provide information on impurities or deleterious elements."
)


class Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def status(data: bytes, name: str, rule_id: str, regime: str = "ca") -> FindingStatus:
    document = parse_bytes(data, name)
    result = CheckDocument(REPO, Clock()).execute(
        document, context_from_answers({"regime": regime}), {rule_id}
    )
    return result.report.findings[0].status


# --- parser -------------------------------------------------------------------------------------


def test_pdf_blocks_styles_pages_and_tables() -> None:
    data = build_pdf(
        [
            PdfPara("Acme Announces PEA Results", size=18, font="Helvetica-Bold"),
            PdfPara(PEA),
            PdfPara(CAUTION, size=7, font="Helvetica-Oblique", color="#808080"),
            PdfTable(
                [["Hole", "From (m)", "To (m)", "Au (g/t)"], ["AB-1", "10.0", "13.0", "12.4"]]
            ),
            PdfPara("Second page text.", page_break_before=True),
        ]
    )
    document = parse_bytes(data, "release.pdf")
    assert document.source_format == "pdf"
    assert document.has_style_info
    for block in document.blocks:
        assert document.text[block.start : block.end] == block.text
    heading, body, caution, table, second = document.blocks
    assert heading.kind == "heading"
    assert heading.style is not None
    assert heading.style.bold
    assert body.text == PEA
    assert body.style is not None
    assert body.style.font_size == 11
    assert caution.text == CAUTION
    assert caution.style is not None
    assert (caution.style.font_size, caution.style.italic, caution.style.color) == (
        7,
        True,
        "808080",
    )
    assert table.kind == "table"
    assert table.table == [
        ["Hole", "From (m)", "To (m)", "Au (g/t)"],
        ["AB-1", "10.0", "13.0", "12.4"],
    ]
    assert second.style is not None
    assert (body.style.page, second.style.page) == (1, 2)


def test_pdf_drill_table_feeds_detectors() -> None:
    data = build_pdf(
        [
            PdfPara("Hole AB-1 intersected 12.4 g/t Au over 3.0 m."),
            PdfTable(
                [
                    ["Hole ID", "Easting", "Northing", "RL", "Dip", "Azimuth", "EOH (m)"],
                    ["AB-1", "512300", "6123400", "350", "-60", "045", "250"],
                ]
            ),
        ]
    )
    assert status(data, "r.pdf", "AU-ER-02", "au") is FindingStatus.FAIL  # no from/to/width columns


# --- prominence unit ------------------------------------------------------------------------------


def _block(i: int, **style: object) -> Block:
    return Block(
        id=f"b{i}", kind="paragraph", text="x", start=i * 3, end=i * 3 + 1, style=Style(**style)
    )


def test_prominence_rules() -> None:
    statement = _block(0, font_size=11, bold=False, italic=False, color="auto", heading_level=0)
    assert prominence_differences(statement, _block(1, font_size=11.4, bold=False)) == []
    assert "font size 9 pt vs 11 pt" in prominence_differences(statement, _block(1, font_size=9))
    assert prominence_differences(statement, _block(1, italic=True))
    heading = _block(0, font_size=16, heading_level=1)
    assert "the statement is a heading but the caution is not" in prominence_differences(
        heading, _block(1, font_size=16, heading_level=0)
    )


def test_proximity_rules() -> None:
    document = parse_text("A\n\nB\n\nC\n\nD")
    a, b, _, d = document.blocks
    assert is_proximate(document, a, b, "adjacent")
    assert not is_proximate(document, a, d, "adjacent")
    assert is_proximate(document, a, d, "anywhere")
    assert not is_proximate(document, a, b, "same_block")


# --- STYLE checks on real files -----------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_equal_prominence_pass_and_fail(fmt: str) -> None:
    def build(size: float) -> bytes:
        if fmt == "docx":
            return build_docx([Para(PEA), Para(CAUTION, size=size)])
        return build_pdf([PdfPara(PEA), PdfPara(CAUTION, size=size)])

    assert status(build(11), f"r.{fmt}", "CA-PEA-01") is FindingStatus.PASS
    assert status(build(8), f"r.{fmt}", "CA-PEA-01") is FindingStatus.FAIL


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_caution_on_another_page_is_not_proximate(fmt: str) -> None:
    if fmt == "docx":
        data = build_docx([Para(VISUAL), Para(VISUAL_CAUTION, page_break_before=True)])
    else:
        data = build_pdf([PdfPara(VISUAL), PdfPara(VISUAL_CAUTION, page_break_before=True)])
    assert status(data, f"r.{fmt}", "AU-VE-02", "au") is FindingStatus.FAIL


def test_heading_needs_heading_caution_docx() -> None:
    data = build_docx([Para(PEA, style="Heading 1"), Para(CAUTION)])
    assert status(data, "r.docx", "CA-PEA-01") is FindingStatus.FAIL


def test_plain_text_prominence_needs_review() -> None:
    document = parse_text(PEA + "\n\n" + CAUTION)
    result = CheckDocument(REPO, Clock()).execute(
        document, context_from_answers({"regime": "ca"}), {"CA-PEA-01"}
    )
    finding = result.report.findings[0]
    assert finding.status is FindingStatus.NEEDS_REVIEW
    assert NO_STYLE_MESSAGE in finding.notes


def test_every_style_rule_runs_on_docx() -> None:
    data = build_docx([Para(VISUAL), Para(VISUAL_CAUTION)])
    assert status(data, "r.docx", "AU-PX-01", "au") is FindingStatus.PASS
