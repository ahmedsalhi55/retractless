"""Sentence splitting that survives mining abbreviations (P.Geo., géo., Inc., decimals)."""

from __future__ import annotations

import re
from functools import lru_cache

from retractless.domain.document import Span

ABBREVIATIONS = frozenset(
    {
        "p.geo",
        "p.eng",
        "p.geol",
        "géo",
        "geo",
        "ing",
        "eng",
        "dr",
        "mr",
        "mrs",
        "ms",
        "prof",
        "inc",
        "ltd",
        "corp",
        "co",
        "no",
        "nos",
        "approx",
        "e.g",
        "i.e",
        "vs",
        "etc",
        "u.s",
        "fig",
        "figs",
        "st",
        "jr",
        "sr",
        "pty",
        "ph.d",
        "m.sc",
        "b.sc",
        "est",
        "avg",
        "max",
        "min",
        "aust",
        "w.a",
        "n.s.w",
        "pr.sci.nat",
        "sci",
        "nat",
        "ave",
        "dept",
        "jan",
        "feb",
        "mar",
        "apr",
        "aug",
        "sept",
        "sep",
        "oct",
        "nov",
        "dec",
        "tel",
        "ref",
        "vol",
        "pp",
    }
)
_CANDIDATE = re.compile(r"[.!?;]?\n|[.!?](?=[\"'”’)\]]*(?:\s|$))")
_NEXT_START = re.compile(r"[\"'“‘(\[]*[A-Z0-9À-ÖØ-Þ•▪●–-]")


def _is_abbreviation(text: str, dot: int) -> bool:
    start = dot
    while start > 0 and not text[start - 1].isspace() and text[start - 1] not in "(,":
        start -= 1
    raw = text[start:dot].rstrip(".")
    token = raw.lower()
    if not token:
        return False
    if token in ABBREVIATIONS:
        return True
    return len(raw) == 1 and raw.isupper()  # initials such as "J." (not units such as "m.")


def _is_boundary(text: str, match: re.Match[str]) -> bool:
    if "\n" in match.group(0):
        return True
    if match.group(0) == "." and _is_abbreviation(text, match.start()):
        return False
    rest = text[match.end() :].lstrip()
    return not rest or bool(_NEXT_START.match(rest))


def sentence_spans(text: str, offset: int = 0) -> list[Span]:
    """Split ``text`` into sentence spans (offsets shifted by ``offset``). Cached per block."""
    return list(_sentence_spans(text, offset))


@lru_cache(maxsize=512)
def _sentence_spans(text: str, offset: int) -> tuple[Span, ...]:
    spans: list[Span] = []
    start = 0
    for match in _CANDIDATE.finditer(text):
        if not _is_boundary(text, match):
            continue
        end = match.end() if match.group(0) != "\n" else match.start()
        _append(spans, text, start, end, offset)
        start = match.end()
    _append(spans, text, start, len(text), offset)
    return tuple(spans)


def _append(spans: list[Span], text: str, start: int, end: int, offset: int) -> None:
    piece = text[start:end]
    stripped_start = start + (len(piece) - len(piece.lstrip()))
    stripped_end = end - (len(piece) - len(piece.rstrip()))
    if stripped_end > stripped_start:
        spans.append(Span(start=stripped_start + offset, end=stripped_end + offset))


def sentence_containing(spans: list[Span], position: int) -> Span | None:
    low, high = 0, len(spans) - 1
    while low <= high:  # spans are sorted and non-overlapping
        middle = (low + high) // 2
        span = spans[middle]
        if position < span.start:
            high = middle - 1
        elif position >= span.end:
            low = middle + 1
        else:
            return span
    return None
