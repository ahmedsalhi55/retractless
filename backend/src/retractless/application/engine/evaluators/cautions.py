"""Cautionary-statement evaluators (content + proximity + equal prominence).

Rules: CA-ET-02, CA-PEA-01, CA-PEA-04, CA-HE-07, CA-MR-09, AU-VE-02, AU-ET-02, AU-HF-09,
AU-PT-03, AU-SS-01, AU-PX-01.

The ``concepts`` in rule params are detection heuristics for the *ideas* a caution must contain.
They are not the official wording: exact wording must be copied from the source (see rule TODOs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, cast

from retractless.application.engine.evaluators.base import (
    all_matches,
    make_finding,
    register,
    sentence_of,
)
from retractless.application.engine.prominence import (
    NO_STYLE_MESSAGE,
    Placement,
    is_proximate,
    prominence_differences,
)
from retractless.application.questions import CheckContext
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import Facts
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, ProfileFlag
from retractless.domain.rules import Rule

FAIL, REVIEW, PASS, NA = (
    FindingStatus.FAIL,
    FindingStatus.NEEDS_REVIEW,
    FindingStatus.PASS,
    FindingStatus.NA,
)


@dataclass(frozen=True)
class CautionSpec:
    name: str
    trigger_flags: list[ProfileFlag]
    concepts: dict[str, list[str]]
    placement: Placement = "anywhere"
    scope: str = "first"  # first | each
    trigger_with: list[ProfileFlag] = field(default_factory=list)
    not_enough: list[str] = field(default_factory=list)
    requires: list[str] = field(
        default_factory=list
    )  # extra regexes that must appear (e.g. inferred)


def parse_spec(name: str, params: dict[str, Any]) -> CautionSpec:
    return CautionSpec(
        name=name,
        trigger_flags=[ProfileFlag(f) for f in params.get("trigger_flags", [])],
        concepts={k: list(v) for k, v in dict(params.get("concepts", {})).items()},
        placement=cast(Placement, params.get("placement", "anywhere")),
        scope=str(params.get("scope", "first")),
        trigger_with=[ProfileFlag(f) for f in params.get("trigger_with", [])],
        not_enough=list(params.get("not_enough", [])),
        requires=list(params.get("requires", [])),
    )


def missing_concepts(text: str, spec: CautionSpec) -> list[str]:
    return [
        name
        for name, patterns in spec.concepts.items()
        if not any(re.search(p, text, re.IGNORECASE) for p in patterns)
    ]


def caution_blocks(document: Document, spec: CautionSpec) -> list[Block]:
    """Blocks that contain every concept (alone, or together with the next block)."""
    found = []
    for index, block in enumerate(document.blocks):
        if not missing_concepts(block.text, spec):
            found.append(block)
        elif index + 1 < len(document.blocks):
            pair = block.text + " " + document.blocks[index + 1].text
            if not missing_concepts(pair, spec) and missing_concepts(
                document.blocks[index + 1].text, spec
            ):
                found.append(block)
    return found


def trigger_blocks(document: Document, profile: ContentProfile, spec: CautionSpec) -> list[Block]:
    spans = profile.spans(*spec.trigger_flags)
    with_spans = profile.spans(*spec.trigger_with)
    blocks: list[Block] = []
    for span in spans:
        block = document.block_at(span.start)
        if block is None or block in blocks:
            continue
        if spec.trigger_with and not any(block.span.contains(s) for s in with_spans):
            continue
        blocks.append(block)
    return blocks


@dataclass
class CautionResult:
    status: FindingStatus
    spans: list[Span]
    missing: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _best_caution(document: Document, statement: Block, cautions: list[Block]) -> Block:
    index = document.block_index(statement.id)
    return min(cautions, key=lambda c: abs(document.block_index(c.id) - index))


def _placement_and_style(
    document: Document, statement: Block, cautions: list[Block], spec: CautionSpec, style: bool
) -> CautionResult:
    proximate = [c for c in cautions if is_proximate(document, statement, c, spec.placement)]
    if not proximate:
        caution = _best_caution(document, statement, cautions)
        return CautionResult(
            FAIL,
            [statement.span, caution.span],
            notes=[f"The caution is not placed as required ({spec.placement})."],
        )
    caution = _best_caution(document, statement, proximate)
    if not style:
        return CautionResult(PASS, [caution.span])
    if not document.has_style_info:
        return CautionResult(REVIEW, [statement.span, caution.span], notes=[NO_STYLE_MESSAGE])
    problems = prominence_differences(statement, caution)
    if problems:
        return CautionResult(
            FAIL,
            [statement.span, caution.span],
            notes=["Not equally prominent: " + "; ".join(problems)],
        )
    return CautionResult(PASS, [caution.span])


def check_caution(
    document: Document, profile: ContentProfile, spec: CautionSpec, style: bool
) -> CautionResult:
    statements = trigger_blocks(document, profile, spec)
    if not statements:
        return CautionResult(NA, [], notes=["No statement that needs this caution was found."])
    if spec.requires and not all(re.search(p, document.text, re.IGNORECASE) for p in spec.requires):
        return CautionResult(NA, [], notes=["The condition for this caution was not found."])
    cautions = caution_blocks(document, spec)
    if not cautions:
        best = min(
            (missing_concepts(b.text, spec) for b in document.blocks),
            key=len,
            default=list(spec.concepts),
        )
        notes = []
        weak = all_matches(document.text, spec.not_enough)
        if weak:
            notes.append(f"'{document.quote(weak[0])}' alone is not enough.")
        return CautionResult(
            FAIL,
            [sentence_of(document, statements[0].span), *weak[:1]],
            missing=[f"caution: {m.replace('_', ' ')}" for m in best],
            notes=notes,
        )
    targets = statements if spec.scope == "each" else statements[:1]
    results = [_placement_and_style(document, s, cautions, spec, style) for s in targets]
    return min(results, key=lambda r: [FAIL, REVIEW, PASS].index(r.status))


def _finding(document: Document, rule: Rule, result: CautionResult) -> Finding:
    return make_finding(
        rule, result.status, document, result.spans, missing=result.missing, notes=result.notes
    )


@register("caution_statement")
def caution_statement(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """A required cautionary statement is present, placed as required and (STYLE) equally
    prominent. Concepts, trigger flags, placement and scope come from the rule params."""
    spec = parse_spec(rule.id, rule.check.params)
    return _finding(document, rule, check_caution(document, profile, spec, rule.check.style))


@register("cautions_proximate")
def cautions_proximate(
    document: Document, facts: Facts, profile: ContentProfile, context: CheckContext, rule: Rule
) -> Finding:
    """AU-PX-01: every caution that is present is proximate and equally prominent (GN31 2.6)."""
    specs = [parse_spec(str(c["name"]), c) for c in rule.check.params.get("cautions", [])]
    results = []
    for spec in specs:
        if not trigger_blocks(document, profile, spec) or not caution_blocks(document, spec):
            continue
        results.append(check_caution(document, profile, spec, style=True))
    if not results:
        return make_finding(
            rule,
            NA,
            document,
            [],
            notes=["No cautionary statement found to check (see the caution rules)."],
        )
    worst = min(results, key=lambda r: [FAIL, REVIEW, PASS, NA].index(r.status))
    return _finding(document, rule, worst)
