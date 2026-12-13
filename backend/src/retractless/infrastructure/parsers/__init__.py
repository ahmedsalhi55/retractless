"""Document parsers. ``parser_for`` picks the adapter by file extension."""

from __future__ import annotations

from retractless.application.ports import DocumentParser, UnsupportedFormatError
from retractless.domain.document import Document
from retractless.infrastructure.parsers.docx import DocxParser
from retractless.infrastructure.parsers.pdf import PdfParser
from retractless.infrastructure.parsers.pptx import PptxParser
from retractless.infrastructure.parsers.text import TextParser, parse_text

SUPPORTED_EXTENSIONS = (".txt", ".md", ".markdown", ".text", ".docx", ".pdf")


def all_parsers() -> list[DocumentParser]:
    return [TextParser(), DocxParser(), PdfParser(), PptxParser()]


def parser_for(filename: str) -> DocumentParser:
    for parser in all_parsers():
        if parser.supports(filename):
            return parser
    raise UnsupportedFormatError(f"unsupported file type: {filename}")


def parse_bytes(data: bytes, filename: str) -> Document:
    return parser_for(filename).parse(data, filename)


__all__ = ["SUPPORTED_EXTENSIONS", "all_parsers", "parse_bytes", "parse_text", "parser_for"]
