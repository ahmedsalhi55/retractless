"""Detector ``lab_mention``: ALS, SGS, Bureau Veritas, Actlabs, MSALabs, Intertek, AGAT + location."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import SP, find_in_blocks, sentence_text
from retractless.domain.document import Document
from retractless.domain.facts import LabMention

LAB = re.compile(
    r"\b(?P<name>ALS(?:\s+(?:Global|Canada|Minerals|Chemex|Geochemistry|Laboratories|Limited))?|"
    r"SGS(?:\s+(?:Canada|Australia|Minerals|Natural Resources|Laboratories))?|"
    # Multi-letter names are matched in any case: releases write "MSALABS", "ACTLABS", "Agat".
    r"(?i:Bureau\s+Veritas|Actlabs|Activation\s+Laboratories|MSA\s?Labs|MS\s?Analytical|"
    r"Intertek(?:\s+Genalysis)?|AGAT(?:\s+Laboratories)?|Nagrom|ChemLab|Genalysis|"
    r"Australian\s+Laboratory\s+Services|Inspectorate|TSL\s+Laboratories|Paragon\s+Geochemical|"
    r"Activation\s+Labs|SRC\s+Geoanalytical(?:\s+Laborator(?:y|ies))?)"
    # Other named labs: "Saskatchewan Research Council Geoanalytical Laboratories".
    r"|(?:(?!The\b|An?\b|Independent\b|Accredited\b|Commercial\b)[A-Z][A-Za-z&]+\s+){1,4}"
    r"(?:Laborator(?:y|ies)|Labs))\b"
)
GENERIC_LAB = re.compile(
    r"\b(?:an?\s+)?(?:independent\s+|accredited\s+|commercial\s+)?"
    r"(?:assay\s+)?(?:laborator(?:y|ies)|lab)\b",
    re.IGNORECASE,
)
_PLACE = r"[A-Z][A-Za-zÀ-ÿ'’.-]+(?:[ ,]+(?:d['’])?[A-Z][A-Za-zÀ-ÿ'’.-]+){0,3}"
LOCATION_AFTER = re.compile(
    rf"^(?:[^.;]{{0,90}}?)\b(?:in|at|located\s+in|facilit(?:y|ies)\s+in|laboratory\s+in)\s+"
    rf"(?:the\s+)?(?P<place>{_PLACE})"
)
# "SGS South Africa (Randfontein)", "ALS Global Laboratory (Canada)"
LOCATION_PAREN = re.compile(
    rf"^(?:{SP}+[A-Z][A-Za-z]+){{0,3}}{SP}*\({SP}*(?P<place>{_PLACE}){SP}*\)"
)
# "to the Vancouver (Langley) facility"
LOCATION_FACILITY = re.compile(
    rf"^[^.;]{{0,40}}?\b(?:to|at)\s+(?:the|its)\s+(?P<place>{_PLACE})(?:\s*\([^)]*\))?\s+"
    r"(?:facility|laboratory|lab|preparation)"
)
LOCATION_BEFORE = re.compile(rf"(?P<place>{_PLACE})\s+(?:laboratory|lab|facility)\s*$")
# "the Whitehorse-based prep facility of ALS"
LOCATION_BASED = re.compile(r"(?P<place>[A-Z][A-Za-z'’]+)-based\b[^.;]{0,60}$")
RELATIONSHIP = re.compile(
    r"independent(?:\s+of\s+the\s+company)?|not\s+related|no\s+relationship|ISO/?IEC\s?17025|"
    r"accredited|owned\s+by\s+the\s+company|related\s+party",
    re.IGNORECASE,
)
_NOT_PLACE = {"The", "This", "Accordance", "Addition", "Order", "Total", "Table", "Figure"}


def _place(match: re.Match[str] | None) -> str | None:
    if match is None:
        return None
    place = match.group("place").rstrip(",. ")
    # "(ISO 17025 accredited)" is not a place: a place name has lower-case letters.
    if place.split()[0].strip(",") in _NOT_PLACE or not any(c.islower() for c in place):
        return None
    return place


def _location(after: str, before: str) -> str | None:
    for found in (
        _place(LOCATION_PAREN.search(after)),
        _place(LOCATION_AFTER.search(after)),
        _place(LOCATION_FACILITY.search(after)),
        _place(LOCATION_BEFORE.search(before)),
        _place(LOCATION_BASED.search(before)),
    ):
        if found:
            return found
    return None


def detect(document: Document) -> list[LabMention]:
    found: list[LabMention] = []
    for hit in find_in_blocks(document, LAB):
        sentence_span, sentence = sentence_text(document, hit.block, hit.span().start)
        relative = hit.span().start - sentence_span.start
        after = sentence[relative + len(hit.text()) :]
        relationship = RELATIONSHIP.search(sentence)
        found.append(
            LabMention(
                span=hit.span(),
                text=hit.text(),
                name=re.sub(r"\s+", " ", hit.match.group("name")),
                location=_location(after, sentence[:relative]),
                relationship=relationship.group(0) if relationship else None,
            )
        )
    return found
