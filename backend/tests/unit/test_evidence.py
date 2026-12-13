"""M5: evidence verifier - quotes must exist in the text; fake quotes are dropped."""

from __future__ import annotations

from retractless.application.engine.evidence import find_quote, normalize, verify_quotes
from retractless.infrastructure.parsers import parse_text

TEXT = (
    "Jane Doe, P.Geo., is the Company’s “qualified person”.\n\nHole AB-25-01 returned 12.4 g/t Au."
)


def test_exact_quote_maps_to_offsets() -> None:
    document = parse_text(TEXT)
    span = find_quote(document, "Hole AB-25-01 returned 12.4 g/t Au")
    assert span is not None
    assert document.quote(span) == "Hole AB-25-01 returned 12.4 g/t Au"


def test_quotes_and_whitespace_are_normalized() -> None:
    document = parse_text(TEXT)
    span = find_quote(document, 'the Company\'s   "qualified person"')
    assert span is not None
    assert document.quote(span) == "the Company’s “qualified person”"


def test_fake_quotes_are_discarded() -> None:
    document = parse_text(TEXT)
    result = verify_quotes(
        document,
        [
            ("Hole AB-25-01 returned 12.4 g/t Au", "ok"),
            ("Hole AB-25-01 returned 99 g/t Au", "invented"),
            ("", "empty"),
        ],
    )
    assert len(result.spans) == 1
    assert result.discarded == 2


def test_normalize() -> None:
    assert normalize("  a \n\t b’s – c  ") == "a b's - c"
