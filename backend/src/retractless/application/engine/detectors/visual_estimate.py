"""Detector ``visual_estimate``: "visual estimate", "visible", "% sulphides", "% chalcopyrite",
"spodumene observed", photo captions of core."""

from __future__ import annotations

import re

from retractless.application.engine.detectors.common import NUM, phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

_MINERALS = (
    r"sulphides?|sulfides?|chalcopyrite|pyrite|pyrrhotite|bornite|pentlandite|"
    r"spodumene|graphite|sphalerite|galena|molybdenite|magnetite|chalcocite|lepidolite|"
    r"massive\s+sulphides?|massive\s+sulfides?|visible\s+gold"
)
TERMS = {
    "visual_estimate": r"\bvisual(?:ly)?\s+estimat\w*",
    "visible_mineral": r"\bvisible\s+(?:gold|sulphides?|sulfides?|minerali[sz]ation|spodumene|"
    r"chalcopyrite|copper|graphite|nickel|pentlandite|bornite)",
    "percent_mineral": rf"\b{NUM}\s?(?:(?:–|-|to)\s?{NUM}\s?)?%\s+(?:total\s+|disseminated\s+|"
    rf"semi-massive\s+)?(?:{_MINERALS})",
    "mineral_observed": rf"\b(?:{_MINERALS})\s+(?:was\s+|were\s+|has\s+been\s+|have\s+been\s+)?"
    r"(?:observed|logged|identified|noted|intersected)",
    "observed_mineral": rf"\b(?:observed|logged|identified)\s+(?:abundant\s+|significant\s+|"
    rf"visible\s+|coarse\s+)?(?:{_MINERALS})",
}
CORE_CAPTION = re.compile(
    r"\b(?:core|core\s+trays?|drill\s+core|RC\s+chips|chip\s+trays?)\b", re.IGNORECASE
)


def detect(document: Document) -> list[Phrase]:
    found = phrases(document, "visual_estimate", TERMS)
    for block in document.blocks:
        if block.kind == "caption" and CORE_CAPTION.search(block.text):
            found.append(
                Phrase(
                    span=block.span,
                    text=block.text,
                    category="visual_estimate",
                    term="core_photo_caption",
                )
            )
    return found
