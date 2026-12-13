"""Detector ``study_mentions``: PEA, scoping study, pre-feasibility/PFS, feasibility study/FS,
production decision."""

from __future__ import annotations

from typing import Literal, cast

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import StudyMention

StudyKind = Literal["pea", "scoping", "pfs", "fs", "production_decision"]
TERMS = {  # abbreviations are case-sensitive; words use scoped (?i:...)
    "pea": r"\bPEA\b|(?i:preliminary\s+economic\s+assessment)",
    "scoping": r"(?i:scoping\s+stud(?:y|ies))",
    "pfs": r"(?i:pre-?\s?feasibility(?:\s+stud(?:y|ies))?)|\bPFS\b",
    "fs": r"(?i:(?<![-\w])(?:definitive\s+|bankable\s+)?feasibility\s+stud(?:y|ies))|\bDFS\b|"
    r"\bBFS\b|\bFS\b",
    "production_decision": r"(?i:production\s+decision|construction\s+decision|decision\s+to\s+"
    r"(?:commence|start|begin|proceed\s+(?:with|to))\s+(?:commercial\s+)?(?:production|mining|"
    r"construction|development))",
}


def detect(document: Document) -> list[StudyMention]:
    return [
        StudyMention(span=p.span, text=p.text, study=cast(StudyKind, p.term))
        for p in phrases(document, "study", TERMS, flags=0)
    ]
