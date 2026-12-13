"""Evidence verification (spec 11.3): every LLM quote must exist in the document text.

Whitespace and quote characters are normalized on both sides before matching; matches are mapped
back to exact offsets in ``Document.text``. Quotes that cannot be found are discarded.
"""

from __future__ import annotations

from dataclasses import dataclass

from retractless.domain.document import Document, Span

_QUOTE_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‚": "'",
        "′": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "″": '"',
        "–": "-",
        "—": "-",
        "‑": "-",
        " ": " ",
    }
)


@dataclass(frozen=True)
class NormalizedText:
    text: str
    origin: list[int]  # origin[i] = index in the original text of normalized char i


def normalize_with_map(text: str) -> NormalizedText:
    chars: list[str] = []
    origin: list[int] = []
    previous_space = True
    for index, char in enumerate(text.translate(_QUOTE_MAP)):
        if char.isspace():
            if previous_space:
                continue
            chars.append(" ")
            origin.append(index)
            previous_space = True
            continue
        chars.append(char)
        origin.append(index)
        previous_space = False
    while chars and chars[-1] == " ":
        chars.pop()
        origin.pop()
    return NormalizedText("".join(chars), origin)


def normalize(text: str) -> str:
    return normalize_with_map(text).text


def find_quote(
    document: Document, quote: str, haystack: NormalizedText | None = None
) -> Span | None:
    """Exact span of ``quote`` in the document after normalization, or None if absent."""
    haystack = haystack or normalize_with_map(document.text)
    full = normalize(quote).strip()
    for needle in (full, full.strip(" .…")):  # exact first, then without trailing ellipsis/dots
        if len(needle) < 3:
            continue
        position = haystack.text.find(needle)
        if position >= 0:
            start = haystack.origin[position]
            end = haystack.origin[position + len(needle) - 1] + 1
            return Span(start=start, end=end)
    return None


@dataclass(frozen=True)
class VerifiedQuotes:
    spans: list[tuple[Span, str | None]]  # (span, reason)
    discarded: int


def verify_quotes(document: Document, quotes: list[tuple[str, str | None]]) -> VerifiedQuotes:
    haystack = normalize_with_map(document.text)
    found: list[tuple[Span, str | None]] = []
    discarded = 0
    for quote, reason in quotes:
        span = find_quote(document, quote, haystack)
        if span is None:
            discarded += 1
        else:
            found.append((span, reason))
    return VerifiedQuotes(found, discarded)
