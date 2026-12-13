"""Standalone HTML report for the QP / lawyer (spec 13). Every value is HTML-escaped."""

from __future__ import annotations

from html import escape

from retractless.domain.document import Document
from retractless.domain.findings import CATEGORY_LABEL, Category, Finding, Report

STYLE = """
body{font-family:system-ui,sans-serif;margin:0;color:#1c1c1c;background:#fafaf9}
header,main,footer{max-width:1100px;margin:0 auto;padding:16px 24px}
h1{font-size:22px;margin:8px 0}.summary{padding:12px;border-left:4px solid #555;background:#fff}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}
.doc{white-space:pre-wrap;background:#fff;padding:16px;border:1px solid #ddd;line-height:1.5}
mark.problem{background:#fecaca}mark.confirm{background:#fde68a}
.card{background:#fff;border:1px solid #ddd;border-radius:6px;padding:12px;margin-bottom:12px}
.problem .badge{background:#b91c1c}.confirm .badge{background:#b45309}.read .badge{background:#475569}
.found .badge{background:#15803d}.not_applicable .badge{background:#6b7280}
.badge{color:#fff;font-size:12px;padding:2px 6px;border-radius:4px;margin-right:6px}
blockquote{margin:8px 0;padding:4px 8px;border-left:3px solid #999;background:#f4f4f5}
footer{font-size:13px;color:#444;border-top:1px solid #ddd}
"""
SEVERITY = {"must_fix": "must fix", "should_fix": "should fix", "check": "check"}
BADGE = {
    Category.PROBLEM: "likely problem",
    Category.CONFIRM: "to confirm",
    Category.READ: "to read",
    Category.FOUND: "found",
    Category.NA: "not applicable",
}
MARKED = (Category.PROBLEM, Category.CONFIRM)


def highlighted(document: Document, findings: list[Finding]) -> str:
    """Marks the evidence of open items. A likely problem wins over an overlapping item to
    confirm, so the most important mark is never hidden inside a longer one."""
    candidates = sorted(
        (
            (ev.start, ev.end, f.category)
            for f in findings
            if f.category in MARKED
            for ev in f.evidence
        ),
        key=lambda m: (m[2] is not Category.PROBLEM, m[0], -m[1]),
    )
    chosen: list[tuple[int, int, Category]] = []
    for start, end, category in candidates:
        if end > start and all(end <= s or start >= e for s, e, _ in chosen):
            chosen.append((start, end, category))
    out, position = [], 0
    for start, end, category in sorted(chosen):
        out.append(escape(document.text[position:start]))
        out.append(f'<mark class="{category.value}">{escape(document.text[start:end])}</mark>')
        position = end
    out.append(escape(document.text[position:]))
    return "".join(out)


def _card(finding: Finding) -> str:
    parts = [
        f'<div class="card {finding.category.value}"><span class="badge">'
        f"{escape(BADGE[finding.category])} · {escape(SEVERITY[finding.severity])}</span>"
        f"<strong>{escape(finding.rule_id)}</strong> {escape(finding.title)}"
        f"<p>{escape(finding.message)}</p>"
    ]
    parts += [f"<blockquote>{escape(ev.quote)}</blockquote>" for ev in finding.evidence[:3]]
    if finding.missing_items:
        items = "".join(f"<li>{escape(m)}</li>" for m in finding.missing_items)
        parts.append(f"<p>Missing:</p><ul>{items}</ul>")
    parts += [f"<p><em>{escape(note)}</em></p>" for note in finding.notes]
    if finding.fix:
        parts.append(f"<p><strong>Suggested fix:</strong> {escape(finding.fix)}</p>")
    source = escape(finding.source_ref)
    if finding.source_url:
        source = f'<a href="{escape(finding.source_url)}">{source}</a>'
    parts.append(f"<p>Source: {source}</p></div>")
    return "".join(parts)


class HtmlRenderer:
    media_type = "text/html; charset=utf-8"

    def render(self, report: Report, document: Document) -> bytes:
        cards = []
        for category in Category:
            group = [f for f in report.findings if f.category is category]
            if group and category is not Category.NA:
                cards.append(
                    f"<h2>{escape(CATEGORY_LABEL[category])} ({len(group)})</h2>"
                    + "".join(_card(f) for f in group)
                )
        counts = ", ".join(
            f"{escape(CATEGORY_LABEL[c].lower())}: {report.counts_by_category[c.value]}"
            for c in Category
            if report.counts_by_category.get(c.value) and c is not Category.NA
        )
        html = (
            f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Retractless pre-check"
            f"</title><style>{STYLE}</style></head><body><header><h1>Retractless pre-check report</h1>"
            f"<p class='summary'>{escape(report.summary)}</p><p>{counts} · regimes: "
            f"{escape(', '.join(report.regimes))} · generated {escape(report.generated_at)}</p>"
            f"</header><main class='grid'><section><h2>Document</h2><div class='doc'>"
            f"{highlighted(document, report.findings)}</div></section><section>{''.join(cards)}"
            f"</section></main><footer><p>{escape(report.footer)}</p></footer></body></html>"
        )
        return html.encode()
