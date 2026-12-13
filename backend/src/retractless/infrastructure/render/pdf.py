"""PDF report renderer (reportlab) for the QP / lawyer."""

from __future__ import annotations

import io
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer

from retractless.domain.document import Document
from retractless.domain.findings import CATEGORY_LABEL, Category, Finding, Report

COLORS = {
    Category.PROBLEM: colors.HexColor("#b91c1c"),
    Category.CONFIRM: colors.HexColor("#b45309"),
    Category.READ: colors.HexColor("#475569"),
    Category.FOUND: colors.HexColor("#15803d"),
    Category.NA: colors.HexColor("#6b7280"),
}
SEVERITY = {"must_fix": "must fix", "should_fix": "should fix", "check": "check"}


def _finding_flow(finding: Finding, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    color = COLORS[finding.category].hexval()[2:]
    flow: list[Flowable] = [
        Paragraph(
            f'<font color="#{color}"><b>{escape(SEVERITY[finding.severity].upper())}</b>'
            f"</font> <b>{escape(finding.rule_id)}</b> {escape(finding.title)}",
            styles["body"],
        )
    ]
    flow.append(Paragraph(escape(finding.message), styles["body"]))
    for ev in finding.evidence[:3]:
        flow.append(Paragraph(f"“{escape(ev.quote[:400])}”", styles["quote"]))
    if finding.missing_items:
        flow.append(
            Paragraph("Missing: " + escape("; ".join(finding.missing_items)), styles["body"])
        )
    for note in finding.notes:
        flow.append(Paragraph(f"<i>{escape(note)}</i>", styles["body"]))
    if finding.fix:
        flow.append(Paragraph(f"<b>Suggested fix:</b> {escape(finding.fix)}", styles["body"]))
    flow.append(Paragraph(f"Source: {escape(finding.source_ref)}", styles["small"]))
    flow.append(Spacer(1, 4 * mm))
    return flow


class PdfRenderer:
    media_type = "application/pdf"

    def render(self, report: Report, document: Document) -> bytes:
        base = getSampleStyleSheet()
        styles: dict[str, ParagraphStyle] = {
            "title": ParagraphStyle("title", parent=base["Title"]),
            "h2": ParagraphStyle("h2", parent=base["Heading2"]),
            "body": ParagraphStyle("body", parent=base["BodyText"], fontSize=9.5, leading=12),
            "quote": ParagraphStyle(
                "quote",
                parent=base["BodyText"],
                fontSize=9,
                leftIndent=8 * mm,
                textColor=colors.HexColor("#374151"),
            ),
            "small": ParagraphStyle(
                "small", parent=base["BodyText"], fontSize=8, textColor=colors.HexColor("#4b5563")
            ),
        }
        flow: list[Flowable] = [
            Paragraph("Retractless pre-check report", styles["title"]),
            Paragraph(escape(report.summary), styles["body"]),
            Spacer(1, 4 * mm),
        ]
        for category in Category:
            group = [f for f in report.findings if f.category is category]
            if group and category is not Category.NA:
                flow.append(Paragraph(f"{CATEGORY_LABEL[category]} ({len(group)})", styles["h2"]))
                for finding in group:
                    flow.extend(_finding_flow(finding, styles))
        flow.append(Paragraph(escape(report.footer), styles["small"]))
        buffer = io.BytesIO()
        SimpleDocTemplate(buffer, pagesize=A4, title="Retractless pre-check report").build(flow)
        return buffer.getvalue()
