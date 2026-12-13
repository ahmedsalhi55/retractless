"""``ListRulePacks`` and ``ExplainRule`` use cases (spec 5.1)."""

from __future__ import annotations

from retractless.application.ports import RulePackRepository
from retractless.domain.document import Frozen
from retractless.domain.rules import Rule


class PackSummary(Frozen):
    id: str
    regime: str
    title: str
    version: str
    status: str
    rule_count: int
    enabled_rules: int
    notes: list[str]


class RuleExplanation(Frozen):
    id: str
    pack_id: str
    title: str
    source_ref: str
    source_url: str | None
    severity: str
    check_kind: str
    message: str
    fix: str | None
    why_it_matters: str | None
    requirement: str | None
    required_items: list[str]
    applies_when: dict[str, object]
    enabled: bool


def list_rule_packs(repository: RulePackRepository) -> list[PackSummary]:
    return [
        PackSummary(
            id=p.id,
            regime=p.regime,
            title=p.title,
            version=p.version,
            status=p.status.value,
            rule_count=len(p.rules),
            enabled_rules=sum(r.enabled for r in p.rules),
            notes=p.notes,
        )
        for p in repository.list_packs()
    ]


def _explain(rule: Rule) -> RuleExplanation:
    return RuleExplanation(
        id=rule.id,
        pack_id=rule.pack_id,
        title=rule.title,
        source_ref=rule.source_ref,
        source_url=rule.source_url,
        severity=rule.severity.value,
        check_kind=rule.check.kind.value,
        message=rule.message,
        fix=rule.fix,
        why_it_matters=rule.why_it_matters,
        requirement=rule.requirement,
        required_items=rule.required_items,
        applies_when=rule.applies_when.model_dump(mode="json", exclude_defaults=True),
        enabled=rule.enabled,
    )


def explain_rule(repository: RulePackRepository, rule_id: str) -> RuleExplanation:
    for pack in repository.list_packs():
        for rule in pack.rules:
            if rule.id == rule_id:
                return _explain(rule)
    raise KeyError(rule_id)
