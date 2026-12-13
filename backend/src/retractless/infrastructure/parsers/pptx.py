"""PowerPoint parser placeholder. SPEC section 5.2/13: .pptx support is planned for v2."""

from __future__ import annotations

from retractless.application.ports import UnsupportedFormatError
from retractless.domain.document import Document


class PptxParser:
    def supports(self, filename: str) -> bool:
        return filename.lower().endswith(".pptx")

    def parse(self, data: bytes, filename: str) -> Document:
        raise UnsupportedFormatError(
            ".pptx is planned for v2 (SPEC 13). Export the presentation to PDF and upload that."
        )
