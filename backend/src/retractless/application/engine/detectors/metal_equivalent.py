"""Detector ``metal_equivalent``: AuEq, CuEq, AgEq, ZnEq, Li2O eq, gold equivalent, copper-equivalent."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import (
    ELEMENT_WORDS,
    GRADE_UNIT,
    NUM,
    SP,
    find_in_blocks,
    grade_unit,
    to_float,
)
from retractless.domain.document import Document
from retractless.domain.facts import MetalEquivalent

_BASES = r"Li2O|U3O8|V2O5|WO3|Au|Ag|Cu|Zn|Pb|Ni|Mo|Sn|Sb|Co|Pt|Pd|Li|Fe|W|U"
_VALUE = rf"(?:(?P<value>{NUM}){SP}?(?P<unit>{GRADE_UNIT}|Moz|koz|oz|Mlb|lb){SP}?)?"
SYMBOL_FORM = re.compile(
    rf"{_VALUE}(?P<label>(?P<base>{_BASES}){SP}?[-_]?{SP}?(?:Eq|eq|EQ)\.?)(?![A-Za-z])"
)
WORD_FORM = re.compile(
    rf"{_VALUE}(?P<label>(?P<base>(?i:gold|silver|copper|zinc|nickel|lithium|uranium|lead|platinum|"
    rf"palladium|tin|molybdenum))[- ](?i:equivalent))"
)


CUTOFF = re.compile(r"\s*(?:grade\s+)?cut[- ]?off", re.IGNORECASE)


def detect(document: Document) -> list[MetalEquivalent]:
    found: list[MetalEquivalent] = []
    for pattern in (SYMBOL_FORM, WORD_FORM):
        for hit in find_in_blocks(document, pattern):
            match = hit.match
            base = match.group("base")
            value = match.group("value")
            after = hit.block.text[match.end() : match.end() + 20]
            cutoff = bool(CUTOFF.match(after))
            found.append(
                MetalEquivalent(
                    span=hit.span(),
                    text=match.group(0),
                    label=match.group("label"),
                    base_element=ELEMENT_WORDS.get(base.lower(), base),
                    value=to_float(value) if value and not cutoff else None,
                    unit=grade_unit(match.group("unit")) if match.group("unit") else None,
                    is_cutoff=cutoff,
                )
            )
    return sorted(found, key=lambda fact: fact.span.start)
