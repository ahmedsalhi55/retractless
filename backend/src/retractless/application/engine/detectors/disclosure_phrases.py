"""Detector ``disclosure_phrases``: extra deterministic signals used by the classifier and the
evaluators (exploration activity, technical report filed, streamlined CP statement, production
target, discovery language, JORC Table 1, consent, global resource, inclusive/exclusive reserves).

These are detection heuristics, not regulatory wording.
"""

from __future__ import annotations

from retractless.application.engine.detectors.common import phrases
from retractless.application.engine.detectors.metal_quantity import COMMODITY_WORDS
from retractless.domain.document import Document
from retractless.domain.facts import Phrase

TERMS: dict[str, dict[str, str]] = {
    "exploration_activity": {
        "drilling": r"\bdrill(?:ing|ed)?\s+(?:program(?:me)?|campaign|results?|holes?)\b|"
        r"\bdiamond\s+drill|\bRC\s+drill|\bintersect(?:ed|ion|s)\b|\bintercepts?\b",
        "sampling": r"\b(?:grab|channel|chip|soil|rock|trench|outcrop|stream\s+sediment)\s+"
        r"samples?\b|\bsampling\b|\btrench(?:ing|es)?\b",
        "assays": r"\bassay(?:s|ed)?\b|\banalytical\s+results\b",
        "geophysics": r"\bgeophysic(?:s|al)\b|\bmapping\s+program|\bprospecting\b",
        "find": rf"\b(?:found|discovered|discovery\s+of|recovered|panned|struck|hit)\s+(?:\w+\s+){{0,3}}?"
        rf"(?:{COMMODITY_WORDS})\b",
        "placer": r"\b(?:placer|alluvial)\s+(?:gold|tin|diamonds?|deposits?|claims?|mining|workings?)\b",
        "showing": rf"\b(?:{COMMODITY_WORDS})\s+(?:showings?|occurrences?|nuggets?|bearing|discovery|"
        r"anomal(?:y|ies)|mineralization|mineralisation)\b",
    },
    "technical_report_filed": {
        "filed": r"(?:has|have)\s+filed\s+(?:an?|the)\s+(?:independent\s+)?(?:NI\s?43-101\s+)?"
        r"technical\s+report|filing\s+of\s+(?:an?|the)\s+(?:independent\s+)?(?:NI\s?43-101\s+)?"
        r"technical\s+report|technical\s+report\s+(?:has\s+been|was)\s+filed",
    },
    "streamlined_cp": {
        "not_aware": r"not\s+aware\s+of\s+any\s+new\s+information\s+or\s+data",
        "original_announcement": r"original\s+(?:market\s+)?announcements?|"
        r"(?:previously|originally)\s+(?:reported|released|announced)\s+(?:in|on)\b",
    },
    "production_target": {
        "production_target": r"production\s+targets?",
        "annual_production": r"(?:average\s+)?annual\s+production\s+of|produce\s+(?:an\s+average\s+"
        r"of\s+)?[\d,.]+\s?(?:koz|Moz|oz|ounces|tonnes|t|Mlb|lb)\b",
    },
    "discovery": {
        "discovery": r"\b(?:new|significant|major|maiden)\s+discovery\b|\bdiscovery\s+hole\b"
    },
    "table1": {"jorc_table1": r"\bTable\s+1\b(?:\s+of\s+the\s+JORC\s+Code)?|JORC\s+Table\s+1"},
    "cp_consent": {"consent": r"\bconsents?\s+to\s+the\s+inclusion\b|form\s+and\s+context"},
    "global_resource": {"global_resource": r"\bglobal\s+(?:mineral\s+)?resources?\b"},
    "reserves_inclusion": {
        "inclusive": r"\binclusive\s+of\b|\bexclusive\s+of\b|\bin\s+addition\s+to\s+(?:the\s+)?"
        r"(?:mineral\s+|ore\s+)?reserves?|\binclude[sd]?\s+(?:the\s+)?(?:mineral\s+|ore\s+)?reserves?",
    },
    "resource_category_mention": {
        "resource_word": r"\b(?:mineral|ore)\s+(?:resources?|reserves?)\b",
    },
}


def detect(document: Document) -> list[Phrase]:
    found: list[Phrase] = []
    for category, terms in TERMS.items():
        found.extend(phrases(document, category, terms))
    return found
