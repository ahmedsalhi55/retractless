"""The "clear evidence" gate: a rule-based check only reports ``fail`` when its evidence is
unambiguous. Otherwise the result becomes ``needs_review`` with a note saying why (spec 3.6,
honest uncertainty). Three cases are demoted:

1. The rule applied only because of a passing mention (a weak profile flag).
2. Every piece of evidence sits in standard legal text (forward-looking statements, exchange
   disclaimers, "not aware of any new information" confirmations).
3. The rule lists ``params.near_miss`` patterns for a missing item, and the draft contains such
   wording: the item may be there in a form the parser does not read.
"""

from __future__ import annotations

import re

from retractless.application.engine.evaluators.base import MAX_EVIDENCE, evidence, sentence_of
from retractless.domain.document import Document, Span
from retractless.domain.facts import Facts
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW = FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW
ANY_ITEM = "*"
WEAK_NOTE = (
    "This check applied only because of a passing mention ({flags}), so it is not reported as a "
    "failure. Check whether the draft actually discloses this."
)
BOILERPLATE_NOTE = (
    "The only evidence is in standard legal text (forward-looking statements, disclaimers or "
    "confirmations), so it is not reported as a failure. Check whether it applies."
)
NEAR_MISS_NOTE = (
    "Wording that may already cover this was found, but Retractless could not confirm it. "
    "Check the highlighted text."
)


# Evidence inside an ASX "not aware of any new information" confirmation can be the point of a
# finding (a streamlined CP statement used where a full one is needed), so only legal text
# proper demotes a failure.
LEGAL_TEXT = {"forward_looking", "exchange_disclaimer"}


def boilerplate_zones(facts: Facts, kinds: set[str] | None = None) -> list[Span]:
    return [p.span for p in facts.phrases_in("boilerplate") if kinds is None or p.term in kinds]


def in_zones(span: Span, zones: list[Span]) -> bool:
    return any(zone.contains(span) for zone in zones)


def weak_flags(rule: Rule, profile: ContentProfile) -> list[ProfileFlag]:
    """The flags that made ``rule`` apply, when all of them are weak (empty list otherwise)."""
    when = rule.applies_when
    weak_all = [f for f in when.profile_all if profile.is_weak(f)]
    present_any = [f for f in when.profile_any if profile.has(f)]
    if weak_all:
        return weak_all
    if present_any and all(profile.is_weak(f) for f in present_any):
        return present_any
    return []


def _near_miss_spans(
    document: Document, rule: Rule, finding: Finding, zones: list[Span]
) -> list[Span] | None:
    """Sentences hinting at every missing item, or None if any missing item has no hint."""
    table = rule.check.params.get("near_miss")
    if not isinstance(table, dict) or not table:
        return None
    items = finding.missing_items or [ANY_ITEM]
    spans: list[Span] = []
    for item in items:
        patterns = table.get(item, table.get(ANY_ITEM))
        if not isinstance(patterns, list):
            return None
        hits = [
            Span(start=m.start(), end=m.end())
            for pattern in patterns
            for m in re.finditer(pattern, document.text, re.IGNORECASE)
        ]
        hits = [h for h in hits if not in_zones(h, zones)]
        if not hits:
            return None
        spans.append(sentence_of(document, hits[0]))
    return spans


def demote(
    finding: Finding,
    document: Document,
    note: str,
    extra: list[Span] | None = None,
    prefix: str = "Not confirmed automatically.",
) -> Finding:
    found = list(finding.evidence)
    seen = {(e.start, e.end) for e in found}
    for span in extra or []:
        if (span.start, span.end) not in seen:
            found.insert(0, evidence(document, span))
            seen.add((span.start, span.end))
    return finding.model_copy(
        update={
            "status": REVIEW,
            "message": f"{prefix} {finding.message}",
            "notes": [*finding.notes, note],
            "evidence": found[:MAX_EVIDENCE],
        }
    )


def gate(
    finding: Finding, rule: Rule, document: Document, facts: Facts, profile: ContentProfile
) -> Finding:
    """Demote a rule-based ``fail`` that rests on unclear evidence to ``needs_review``."""
    if finding.status is not FAIL:
        return finding
    if weak := weak_flags(rule, profile):
        names = ", ".join(f.value.replace("_", " ") for f in weak)
        return demote(finding, document, WEAK_NOTE.format(flags=names))
    zones = boilerplate_zones(facts)
    legal = boilerplate_zones(facts, LEGAL_TEXT)
    spans = [Span(start=e.start, end=e.end) for e in finding.evidence]
    if spans and legal and all(in_zones(s, legal) for s in spans):
        return demote(finding, document, BOILERPLATE_NOTE)
    hints = _near_miss_spans(document, rule, finding, zones)
    if hints is not None:
        return demote(finding, document, NEAR_MISS_NOTE, hints)
    return finding
