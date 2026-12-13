"""JSON report renderer (API export)."""

from __future__ import annotations

import json
from typing import Any

from retractless.domain.document import Document
from retractless.domain.findings import Report


def report_payload(report: Report, document: Document) -> dict[str, Any]:
    return {
        "report": report.model_dump(mode="json"),
        "document": {
            "text": document.text,
            "source_format": document.source_format,
            "has_style_info": document.has_style_info,
            "blocks": [
                {"id": b.id, "kind": b.kind, "start": b.start, "end": b.end}
                for b in document.blocks
            ],
        },
    }


class JsonRenderer:
    media_type = "application/json"

    def render(self, report: Report, document: Document) -> bytes:
        return json.dumps(report_payload(report, document), ensure_ascii=False, indent=2).encode()
