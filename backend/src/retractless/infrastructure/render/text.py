"""Plain-text findings table for the CLI."""

from __future__ import annotations

import textwrap

from retractless.domain.document import Document
from retractless.domain.findings import CATEGORY_LABEL, Category, Report

LABELS = {
    Category.PROBLEM: "PROBLEM",
    Category.CONFIRM: "CONFIRM",
    Category.READ: "READ",
    Category.FOUND: "found",
    Category.NA: "n/a",
}
SEVERITY = {"must_fix": "MUST", "should_fix": "SHOULD", "check": "CHECK"}


class TextRenderer:
    media_type = "text/plain"

    def __init__(self, show_pass: bool = False, width: int = 110) -> None:
        self._show_pass = show_pass
        self._width = width

    def render(self, report: Report, document: Document) -> bytes:
        lines = [report.summary, ""]
        lines.append(f"{'ITEM':<7} {'SEV':<7} {'RULE':<10} MESSAGE / EVIDENCE")
        lines.append("-" * self._width)
        for finding in report.findings:
            if not self._show_pass and finding.category in (Category.FOUND, Category.NA):
                continue
            head = f"{LABELS[finding.category]:<7} {SEVERITY[finding.severity]:<7} {finding.rule_id:<10} "
            body = textwrap.wrap(finding.message, self._width - len(head)) or [""]
            lines.append(head + body[0])
            lines.extend(" " * len(head) + part for part in body[1:])
            for item in finding.missing_items:
                lines.append(" " * len(head) + f"missing: {item}")
            for evidence in finding.evidence[:2]:
                quote = evidence.quote.replace("\n", " ")
                quote = quote if len(quote) < 90 else quote[:87] + "..."
                lines.append(" " * len(head) + f'"{quote}" [{evidence.start}:{evidence.end}]')
            for note in finding.notes:
                lines.append(" " * len(head) + f"note: {note}")
            lines.append(" " * len(head) + f"source: {finding.source_ref}")
        counts = ", ".join(
            f"{CATEGORY_LABEL[c].lower()}={report.counts_by_category.get(c.value, 0)}"
            for c in Category
        )
        lines += ["-" * self._width, f"Counts: {counts}", "", report.footer]
        return ("\n".join(lines) + "\n").encode()
