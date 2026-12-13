"""Shared regex building blocks and helpers for the deterministic detectors (spec 9)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from retractless.application.engine.sentences import sentence_containing, sentence_spans
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import Phrase

NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
SP = r"[ \t ]"
RANGE_SEP = rf"{SP}?(?:–|—|-|to){SP}?"

ELEMENT_SYMBOLS = (
    "Li2O",
    "U3O8",
    "V2O5",
    "WO3",
    "Nb2O5",
    "Ta2O5",
    "MoS2",
    "TREO",
    "MREO",
    "HREO",
    "REO",
    "TGC",
    "2PGE",
    "3PGE",
    "PGE",
    "PGM",
    "3E",
    "4E",
    "6E",
    "Au",
    "Ag",
    "Cu",
    "Zn",
    "Pb",
    "Ni",
    "Co",
    "Mo",
    "Sn",
    "Fe",
    "Mn",
    "Pt",
    "Pd",
    "Sb",
    "Bi",
    "Li",
    "Te",
    "Ga",
    "Ge",
    "Cr",
    "Ti",
    "Rh",
    "Cs",
    "Sc",
    "Zr",
    "Ta",
    "Nb",
    "W",
    "U",
    "V",
    "S",
)
ELEMENT_WORDS = {
    "gold": "Au",
    "silver": "Ag",
    "copper": "Cu",
    "zinc": "Zn",
    "lead": "Pb",
    "nickel": "Ni",
    "cobalt": "Co",
    "molybdenum": "Mo",
    "tin": "Sn",
    "platinum": "Pt",
    "palladium": "Pd",
    "antimony": "Sb",
    "lithium oxide": "Li2O",
    "lithium": "Li",
    "uranium": "U3O8",
    "tungsten": "W",
    "vanadium": "V",
    "graphite": "TGC",
    "iron": "Fe",
    "manganese": "Mn",
    "scandium": "Sc",
    "zirconium": "Zr",
    "gallium": "Ga",
    "germanium": "Ge",
}
_SYMBOLS = "|".join(sorted(ELEMENT_SYMBOLS, key=len, reverse=True))
_WORDS = "|".join(sorted(ELEMENT_WORDS, key=len, reverse=True))
# Any oxide written as a formula (Ga2O3, Sc2O3, Y2O3, B2O3, Cs2O, K2O, Al2O3, MgO, ...).
_OXIDE = r"(?:[A-Z][a-z]?\d{0,2}){1,2}O\d{0,2}"
ELEMENT = (
    rf"(?:(?:{_SYMBOLS}|NdPr|CREO|{_OXIDE})(?:{SP}?[Ee][Qq]\.?)?(?![A-Za-z0-9])"
    rf"|(?i:(?:{_WORDS})(?:{SP}+equivalent)?\b))"
)

GRADE_UNITS = {
    "g/t": "g/t",
    "gpt": "g/t",
    "g/tonne": "g/t",
    "grams per tonne": "g/t",
    "ppm": "ppm",
    "ppb": "ppb",
    "%": "%",
    "per cent": "%",
    "percent": "%",
    "oz/t": "oz/t",
    "oz/ton": "oz/t",
    "opt": "oz/t",
    "ounces per ton": "oz/t",
    "kg/t": "kg/t",
    "lb/t": "lb/t",
}
GRADE_UNIT = "|".join(re.escape(u) for u in sorted(GRADE_UNITS, key=len, reverse=True))
GRADE = rf"(?P<value>{NUM}){SP}?(?P<unit>{GRADE_UNIT}){SP}?(?P<element>{ELEMENT})"

LENGTH_UNITS = {
    "m": "m",
    "metre": "m",
    "metres": "m",
    "meter": "m",
    "meters": "m",
    "ft": "ft",
    "feet": "ft",
    "foot": "ft",
}
LENGTH = (
    rf"(?P<width>{NUM}){SP}?(?P<wunit>(?i:metres|meters|metre|meter|feet|foot)|ft|m)(?![A-Za-z/])"
)

TONNAGE_UNITS = {
    "gt": 1e9,
    "bt": 1e9,
    "mt": 1e6,
    "million tonnes": 1e6,
    "million tons": 1e6,
    "mtonnes": 1e6,
    "m tonnes": 1e6,
    "kt": 1e3,
    "thousand tonnes": 1e3,
    "tonnes": 1.0,
    "tons": 1.0,
    "t": 1.0,
}
# "609 (Mt)" is written in some releases.
TONNAGE = (
    rf"(?P<tonnes>{NUM}){SP}?\(?(?P<tunit>(?i:million{SP}+tonnes|million{SP}+tons|thousand{SP}+tonnes"
    rf"|tonnes|tons)|M{SP}+tonnes|Mtonnes|Mt|kt|Gt|Bt|t)(?![A-Za-z/])\)?"
)
CONTAINED_UNITS = {
    "moz": ("oz", 1e6),
    "m oz": ("oz", 1e6),
    "k oz": ("oz", 1e3),
    "thousand ounces": ("oz", 1e3),
    "thousand oz": ("oz", 1e3),
    "m ounces": ("oz", 1e6),
    "million oz": ("oz", 1e6),
    "million ounces": ("oz", 1e6),
    "koz": ("oz", 1e3),
    "oz": ("oz", 1.0),
    "ounces": ("oz", 1.0),
    "blb": ("lb", 1e9),
    "billion pounds": ("lb", 1e9),
    "billion lbs": ("lb", 1e9),
    "million lbs": ("lb", 1e6),
    "mlb": ("lb", 1e6),
    "mlbs": ("lb", 1e6),
    "million pounds": ("lb", 1e6),
    "lb": ("lb", 1.0),
    "lbs": ("lb", 1.0),
    "pounds": ("lb", 1.0),
    "mt": ("t", 1e6),
    "kt": ("t", 1e3),
    "tonnes": ("t", 1.0),
    "t": ("t", 1.0),
}


def to_float(text: str) -> float:
    return float(text.replace(",", ""))


def element_symbol(raw: str) -> str:
    """Normalize an element as written (``gold``, ``Au``, ``Au Eq``) to a symbol."""
    clean = raw.strip()
    lowered = clean.lower()
    if lowered in ELEMENT_WORDS:
        return ELEMENT_WORDS[lowered]
    equivalent = re.match(rf"(.+?){SP}+equivalent$", lowered)
    if equivalent and equivalent.group(1) in ELEMENT_WORDS:
        return ELEMENT_WORDS[equivalent.group(1)] + "Eq"  # "copper equivalent" -> "CuEq"
    return re.sub(rf"{SP}?[Ee][Qq]\.?$", "Eq", clean)


def grade_unit(raw: str) -> str:
    return GRADE_UNITS.get(raw.lower(), raw)


def length_unit(raw: str) -> str:
    return LENGTH_UNITS.get(raw.lower(), raw)


def tonnes_value(number: str, unit: str) -> float:
    factor = TONNAGE_UNITS.get(re.sub(rf"{SP}+", " ", unit.lower()), 1.0)
    return to_float(number) * factor


@dataclass(frozen=True)
class BlockMatch:
    block: Block
    match: re.Match[str]

    def span(self, group: int | str = 0) -> Span:
        start, end = self.match.span(group)
        return Span(start=self.block.start + start, end=self.block.start + end)

    def text(self, group: int | str = 0) -> str:
        return self.match.group(group)


def find_in_block(block: Block, pattern: re.Pattern[str]) -> Iterator[BlockMatch]:
    for match in pattern.finditer(block.text):
        yield BlockMatch(block, match)


def find_in_blocks(document: Document, pattern: re.Pattern[str]) -> Iterator[BlockMatch]:
    """Run ``pattern`` block by block so that matches never cross block boundaries."""
    for block in document.blocks:
        yield from find_in_block(block, pattern)


def block_sentences(block: Block) -> list[Span]:
    return sentence_spans(block.text, offset=block.start)


def sentence_text(document: Document, block: Block, absolute_pos: int) -> tuple[Span, str]:
    """The sentence (span and text) inside ``block`` that contains ``absolute_pos``."""
    span = sentence_containing(block_sentences(block), absolute_pos)
    if span is None:
        span = block.span
    return span, document.text[span.start : span.end]


def compile_terms(
    terms: dict[str, str], flags: int = re.IGNORECASE
) -> list[tuple[str, re.Pattern[str]]]:
    return [(name, re.compile(pattern, flags)) for name, pattern in terms.items()]


def phrase_hits(
    document: Document, terms: list[tuple[str, re.Pattern[str]]]
) -> Iterator[tuple[str, BlockMatch]]:
    for name, pattern in terms:
        for hit in find_in_blocks(document, pattern):
            yield name, hit


def phrases(
    document: Document, category: str, terms: dict[str, str], flags: int = re.IGNORECASE
) -> list[Phrase]:
    """Run named term patterns and return ``Phrase`` facts of one category."""
    found = [
        Phrase(span=hit.span(), text=hit.text(), category=category, term=name)
        for name, hit in phrase_hits(document, compile_terms(terms, flags))
    ]
    found.sort(key=lambda fact: (fact.span.start, fact.span.end))
    unique: list[Phrase] = []
    for fact in found:
        if not unique or not fact.span.overlaps(unique[-1].span):
            unique.append(fact)
    return unique


_QUOTED_ABBREVIATION = re.compile(r"\(\s*[\"“”'‘’][^()\n]{1,12}[\"“”'‘’]\s*\)")


def blank_abbreviations(text: str) -> str:
    """Replace defined-term brackets such as ("Mt") or (“g/t”) with spaces of the same length,
    so figures written as 40.8 million tonnes ("Mt") parse while offsets stay unchanged."""
    return _QUOTED_ABBREVIATION.sub(lambda m: " " * len(m.group(0)), text)
