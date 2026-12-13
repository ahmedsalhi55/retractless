"""Detector ``units``: g/t, gpt, ppm, ppb, %, oz/t, opt, lb, Mt, kt, t, oz, Moz, koz, m, ft."""

from __future__ import annotations

import re
from typing import Literal

from retractless.application.engine.detectors.common import NUM, SP, find_in_blocks
from retractless.domain.document import Document
from retractless.domain.facts import UnitMention

Dimension = Literal["grade", "mass", "metal", "length"]
UNIT = re.compile(
    rf"(?<![\w.]){NUM}{SP}?(?P<unit>g/t|gpt|ppm|ppb|%|oz/t|opt|Moz|koz|oz|Mlbs?|lbs?|Mt|kt|t|"
    rf"tonnes|metres|meters|m|ft|feet)(?![A-Za-z/])"
)
NORMAL: dict[str, tuple[str, Dimension]] = {
    "g/t": ("g/t", "grade"),
    "gpt": ("g/t", "grade"),
    "ppm": ("ppm", "grade"),
    "ppb": ("ppb", "grade"),
    "%": ("%", "grade"),
    "oz/t": ("oz/t", "grade"),
    "opt": ("oz/t", "grade"),
    "moz": ("Moz", "metal"),
    "koz": ("koz", "metal"),
    "oz": ("oz", "metal"),
    "mlb": ("Mlb", "metal"),
    "mlbs": ("Mlb", "metal"),
    "lb": ("lb", "metal"),
    "lbs": ("lb", "metal"),
    "mt": ("Mt", "mass"),
    "kt": ("kt", "mass"),
    "t": ("t", "mass"),
    "tonnes": ("t", "mass"),
    "metres": ("m", "length"),
    "meters": ("m", "length"),
    "m": ("m", "length"),
    "ft": ("ft", "length"),
    "feet": ("ft", "length"),
}


def detect(document: Document) -> list[UnitMention]:
    found: list[UnitMention] = []
    for hit in find_in_blocks(document, UNIT):
        raw = hit.match.group("unit")
        unit, dimension = NORMAL[raw.lower()] if raw not in ("Mt", "M") else ("Mt", "mass")
        found.append(
            UnitMention(span=hit.span("unit"), text=raw, unit=unit, raw=raw, dimension=dimension)
        )
    return found
