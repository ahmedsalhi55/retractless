"""Detector ``code_mentions``: NI 43-101, JORC, SAMREC, S-K 1300, PERC, CIM, historical/historic
estimates, "non-compliant", "not NI 43-101 compliant"."""

from __future__ import annotations

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import CodeMention

TERMS = {
    "non_compliant": r"non[- ]compliant|not\s+(?:NI\s?43-101|JORC|CIM)[- ](?:code[- ])?compliant|"
    r"not\s+compliant\s+with\s+(?:NI\s?43-101|the\s+JORC|JORC|CIM)|not\s+(?:been\s+)?(?:reported|"
    r"prepared)\s+in\s+accordance\s+with\s+(?:NI\s?43-101|the\s+JORC|JORC)",
    "NI 43-101": r"\bNI\s?43-101\b|National\s+Instrument\s+43-101",
    "JORC": r"\bJORC(?:\s+Code)?(?:\s+\(?20(?:04|12)\)?)?",
    "SAMREC": r"\bSAMREC\b",
    "S-K 1300": r"\bS-?K\s?1300\b|Regulation\s+S-K|subpart\s+1300",
    "PERC": r"\bPERC\b",
    "CIM": r"\bCIM\b(?:\s+Definition\s+Standards)?",
    "historical": r"\bhistoric(?:al)?\s+(?:(?:mineral|ore)\s+)?(?:resources?|reserves?|estimates?|"
    r"tonnages?|figures)\b",
    "foreign_estimate": r"\bforeign\s+estimates?\b",
}


def detect(document: Document) -> list[CodeMention]:
    return [
        CodeMention(span=p.span, text=p.text, code=p.term) for p in phrases(document, "code", TERMS)
    ]
