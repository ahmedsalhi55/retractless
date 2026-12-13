"""Picks the rules whose ``applies_when`` matches the profile, context and regime (spec 7.5)."""

from __future__ import annotations

from dataclasses import dataclass

from retractless.application.questions import CheckContext
from retractless.domain.document import Span
from retractless.domain.profile import ContentProfile, Regime
from retractless.domain.rules import Applicability, PackStatus, Rule, RulePack

ACTIVE_PACK_STATUSES = {PackStatus.IN_FORCE, PackStatus.QUALITY}


@dataclass(frozen=True)
class Selected:
    rule: Rule
    regimes: frozenset[Regime]  # the context regimes under which the rule applies
    trigger_spans: tuple[Span, ...]  # evidence spans of the flags that made it apply


def _context_matches(when: Applicability, context: CheckContext) -> bool:
    if when.doc_type and context.doc_type not in when.doc_type:
        return False
    if when.first_disclosure is not None and when.first_disclosure != context.first_disclosure:
        return False
    return when.material_project is None or when.material_project == context.material_project


def _profile_matches(when: Applicability, profile: ContentProfile, regime: Regime) -> bool:
    if when.profile_all and not all(profile.has(flag, regime) for flag in when.profile_all):
        return False
    return not when.profile_any or any(profile.has(flag, regime) for flag in when.profile_any)


def applies(rule: Rule, profile: ContentProfile, context: CheckContext) -> Selected | None:
    when = rule.applies_when
    if not _context_matches(when, context):
        return None
    regimes = frozenset(
        regime
        for regime in context.regimes & set(when.regime)
        if _profile_matches(when, profile, regime)
    )
    if not regimes:
        return None
    spans = profile.spans(*when.profile_any, *when.profile_all)
    return Selected(rule=rule, regimes=regimes, trigger_spans=tuple(spans))


def select_rules(
    packs: list[RulePack],
    profile: ContentProfile,
    context: CheckContext,
    rule_ids: set[str] | None = None,
) -> list[Selected]:
    """Enabled rules from in-force packs that apply. ``rule_ids`` restricts the run (tests)."""
    selected: list[Selected] = []
    for pack in packs:
        if pack.status not in ACTIVE_PACK_STATUSES:
            continue
        for rule in pack.rules:
            if not rule.enabled or (rule_ids is not None and rule.id not in rule_ids):
                continue
            if (match := applies(rule, profile, context)) is not None:
                selected.append(match)
    return selected
