"""Detector ``metal_quantity``: a quantity of metal or mineral stated on its own, such as
``3kg of gold``, ``50 oz of silver``, ``2 tonnes of copper`` or ``12 kg gold nuggets``.

These are scientific/technical statements even without a grade. Quantities inside resource
figures, exploration targets or production targets are excluded later by the classifier.
"""

from __future__ import annotations

from retractless.application.engine.detectors.common import NUM, phrases
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

COMMODITY_WORDS = (
    r"gold|silver|copper|zinc|lead|nickel|cobalt|lithium|uranium|platinum|palladium|tin|tungsten|"
    r"molybdenum|graphite|rare\s+earths?|diamonds?|spodumene|vanadium|manganese|iron\s+ore"
)
_UNITS = (
    r"kilograms?|kilos?|kgs?|grams?|grammes?|g|troy\s+ounces?|ounces?|oz|Moz|koz|pounds?|lbs?|"
    r"Mlbs?|tonnes?|tons?|t|kt|carats?|ct"
)
TERMS = {
    "metal_quantity": rf"(?<![\w.]){NUM}\s?(?:{_UNITS})\.?\s+(?:of\s+)?(?:contained\s+|recoverable\s+|"
    rf"recovered\s+|placer\s+|alluvial\s+|visible\s+|raw\s+|fine\s+)?(?:{COMMODITY_WORDS})\b"
    r"(?!\s*(?:oxides?\s+|metal\s+)?(?:per\s+(?:tonne|ton|t)\b|/\s?t\b))",
}


def detect(document: Document) -> list[Phrase]:
    return phrases(document, "metal_quantity", TERMS)
