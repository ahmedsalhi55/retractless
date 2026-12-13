"""``CheckDocument`` use case (spec 7): parse -> context -> detect -> classify -> select ->
evaluate -> verify evidence -> aggregate. Each step is a separate, unit-tested function."""

from __future__ import annotations

import logging
import re
import time
from collections import Counter
from typing import Protocol

from retractless.application.engine.certainty import demote, gate
from retractless.application.engine.classifier import classify
from retractless.application.engine.detectors import run_detectors
from retractless.application.engine.evaluators import REGISTRY
from retractless.application.engine.evaluators.base import make_finding, sentence_of
from retractless.application.engine.selector import Selected, select_rules
from retractless.application.ports import Clock, MissingRecordingError, RulePackRepository
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Frozen
from retractless.domain.facts import Facts
from retractless.domain.findings import (
    CATEGORY_ORDER,
    Category,
    Finding,
    FindingStatus,
    Report,
)
from retractless.domain.profile import ContentProfile, FlagEvidence, ProfileFlag
from retractless.domain.rules import SEVERITY_ORDER, CheckKind, RulePack, Severity

logger = logging.getLogger("retractless.check")
FAIL, REVIEW, PASS, NA = (
    FindingStatus.FAIL,
    FindingStatus.NEEDS_REVIEW,
    FindingStatus.PASS,
    FindingStatus.NA,
)
NO_LLM_NOTE = "AI review is not configured, so this judgment check was not run. Review it manually."
UNPROVEN_NOTE = (
    "This check has not yet proven reliable on real releases, so it is listed for you to confirm "
    "rather than as a problem."
)


class LLMRuleEvaluator(Protocol):
    """Implemented by ``engine.llm_evaluator.LLMEvaluator`` (M5)."""

    def evaluate(
        self,
        selected: Selected,
        document: Document,
        facts: Facts,
        profile: ContentProfile,
        context: CheckContext,
    ) -> Finding: ...

    def confirm_flag(
        self, document: Document, flag: ProfileFlag, evidence: FlagEvidence
    ) -> bool: ...

    def verify_failure(
        self,
        selected: Selected,
        finding: Finding,
        document: Document,
        facts: Facts,
        context: CheckContext,
    ) -> Finding: ...

    @property
    def runs_judgments(self) -> bool: ...


class CheckResult(Frozen):
    report: Report
    document: Document
    facts: Facts
    profile: ContentProfile


def detect(document: Document) -> Facts:
    return run_detectors(document)


def combine(deterministic: Finding, llm: Finding) -> Finding:
    """Spec 11.3: deterministic FAIL + LLM PASS -> needs_review (never silently pass)."""
    if deterministic.status is FAIL and llm.status is PASS:
        return llm.model_copy(
            update={
                "status": REVIEW,
                "notes": [
                    *llm.notes,
                    "The rule-based check failed but the AI check passed: review manually.",
                ],
            }
        )
    if deterministic.status is REVIEW:
        return llm.model_copy(update={"notes": [*deterministic.notes, *llm.notes]})
    return deterministic


def _not_run(selected: Selected, document: Document) -> Finding:
    rule = selected.rule
    spans = [sentence_of(document, s) for s in selected.trigger_spans[:2]]
    finding = make_finding(
        rule,
        REVIEW,
        document,
        spans,
        notes=[NO_LLM_NOTE],
        message=f"Needs review: {rule.requirement or rule.message}",
    )
    return finding.model_copy(update={"decided_by": "nobody"})


def checklist_policy(finding: Finding, selected: Selected, document: Document) -> Finding:
    """Checklist mode: a rule-based failure is a likely problem only if the rule is proven on
    real releases or the AI second check confirmed it; otherwise the user confirms it."""
    if finding.status is not FAIL or finding.decided_by != "rules":
        return finding
    if selected.rule.proven or finding.ai_verdict == "confirmed":
        return finding
    return demote(finding, document, UNPROVEN_NOTE, prefix="Please confirm:")


def condition_missing(selected: Selected, document: Document) -> bool:
    """``params.requires_any``: extra text conditions a rule needs before it applies."""
    patterns = selected.rule.check.params.get("requires_any", [])
    return bool(patterns) and not any(re.search(p, document.text, re.IGNORECASE) for p in patterns)


def evaluate_selected(
    selected: Selected,
    document: Document,
    facts: Facts,
    profile: ContentProfile,
    context: CheckContext,
    llm: LLMRuleEvaluator | None,
) -> Finding:
    rule = selected.rule
    if condition_missing(selected, document):
        return make_finding(
            rule, NA, document, [], notes=["The condition for this rule was not found."]
        )
    deterministic = None
    if rule.check.evaluator:
        deterministic = REGISTRY[rule.check.evaluator](document, facts, profile, context, rule)
        deterministic = gate(deterministic, rule, document, facts, profile)
        if deterministic.status is FAIL and llm is not None:
            # Second opinion; a refuted failure goes to review, never to pass (spec 11.3).
            return llm.verify_failure(selected, deterministic, document, facts, context)
    judge = llm if llm is not None and llm.runs_judgments else None
    if rule.check.kind in (CheckKind.DET, CheckKind.STYLE) and deterministic is not None:
        return deterministic
    if rule.check.kind is CheckKind.HYB and deterministic is not None:
        if deterministic.status is not REVIEW or judge is None:
            return deterministic
        return combine(deterministic, judge.evaluate(selected, document, facts, profile, context))
    if judge is None:
        return _not_run(selected, document)
    return judge.evaluate(selected, document, facts, profile, context)


def ensure_evidence(finding: Finding, selected: Selected, document: Document) -> Finding:
    """Spec 3.2: every fail/needs_review points at text (the trigger sentence if nothing else)."""
    if finding.evidence or finding.status in (PASS, NA) or not selected.trigger_spans:
        return finding
    fallback = make_finding(
        selected.rule, finding.status, document, [sentence_of(document, selected.trigger_spans[0])]
    )
    return finding.model_copy(update={"evidence": fallback.evidence})


def evaluate_all(
    selected: list[Selected],
    document: Document,
    facts: Facts,
    profile: ContentProfile,
    context: CheckContext,
    llm: LLMRuleEvaluator | None,
    checklist: bool = False,
) -> list[Finding]:
    findings = []
    for item in selected:
        started = time.perf_counter()
        try:
            finding = evaluate_selected(item, document, facts, profile, context, llm)
        except MissingRecordingError:
            raise  # tests replaying recordings must see this, not a needs_review
        except Exception as exc:  # one broken rule must not break the report
            logger.error(
                "rule_error", extra={"rule_id": item.rule.id, "error_type": type(exc).__name__}
            )
            finding = make_finding(
                item.rule,
                REVIEW,
                document,
                [],
                notes=[f"Internal error while checking ({type(exc).__name__})."],
            )
        finding = ensure_evidence(finding, item, document)
        if checklist:
            finding = checklist_policy(finding, item, document)
        logger.info(
            "rule_evaluated",
            extra={
                "rule_id": item.rule.id,
                "status": finding.status.value,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        findings.append(finding)
    return findings


def sort_findings(findings: list[Finding]) -> list[Finding]:
    """Checklist order: likely problems, to confirm, to read, found; then by severity."""
    return sorted(
        findings,
        key=lambda f: (CATEGORY_ORDER[f.category], SEVERITY_ORDER[Severity(f.severity)], f.rule_id),
    )


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def summary_text(findings: list[Finding], technical: bool = True) -> str:
    """Never says "compliant" (spec 3.1). When no scientific or technical content was recognized,
    it says so instead of implying a clean result (spec 3.6, honest uncertainty)."""
    applied = [f for f in findings if f.status is not NA]
    counts = Counter(f.category for f in applied)
    checks = _plural(len(applied), "check that applied", "checks that applied")
    tail = (
        "This is not a compliance opinion. Your qualified person and legal counsel must "
        "review this disclosure."
    )
    if not technical:
        return (
            "No scientific or technical content (results, samples, estimates, studies) was "
            f"recognized, so only general checks ran ({checks}). If the draft does contain "
            f"technical information, Retractless may have missed it: review it manually. {tail}"
        )
    open_parts = [
        _plural(counts[Category.PROBLEM], "likely problem", "likely problems"),
        _plural(counts[Category.CONFIRM], "item to confirm", "items to confirm"),
        _plural(counts[Category.READ], "check to read", "checks to read"),
    ]
    opened = [
        part
        for part, category in zip(
            open_parts, (Category.PROBLEM, Category.CONFIRM, Category.READ), strict=True
        )
        if counts[category]
    ]
    found = counts[Category.FOUND]
    found_text = (
        f"; {_plural(found, 'requirement was', 'requirements were')} found in the draft"
        if found
        else ""
    )
    if not opened:
        return f"No open items from the {checks}{found_text}. {tail}"
    listed = opened[0] if len(opened) == 1 else ", ".join(opened[:-1]) + " and " + opened[-1]
    return f"{listed} from the {checks}{found_text}. {tail}"


def aggregate(
    findings: list[Finding],
    context: CheckContext,
    packs: list[RulePack],
    profile: ContentProfile,
    generated_at: str,
) -> Report:
    ordered = sort_findings(findings)
    applied = [f for f in ordered if f.status is not NA]
    return Report(
        findings=ordered,
        checks_applied=len(applied),
        counts_by_status=dict(Counter(f.status.value for f in ordered)),
        counts_by_severity=dict(Counter(f.severity for f in applied if f.status in (FAIL, REVIEW))),
        counts_by_category=dict(Counter(f.category.value for f in ordered)),
        summary=summary_text(ordered, profile.has(ProfileFlag.SCIENTIFIC_TECHNICAL)),
        regimes=sorted(r.value for r in context.regimes),
        pack_versions={p.id: p.version for p in packs},
        profile_flags=[f.value for f in profile.active()],
        generated_at=generated_at,
    )


class CheckDocument:
    def __init__(
        self,
        rulepacks: RulePackRepository,
        clock: Clock,
        llm: LLMRuleEvaluator | None = None,
        *,
        checklist: bool = False,
    ) -> None:
        """``checklist``: the product's mode (see ``checklist_policy``). Off, the raw rule
        results are reported, which is what rule fixtures and the evaluation measure."""
        self._rulepacks = rulepacks
        self._clock = clock
        self._llm = llm
        self._checklist = checklist

    def execute(
        self, document: Document, context: CheckContext, rule_ids: set[str] | None = None
    ) -> CheckResult:
        facts = detect(document)
        confirm = None
        if self._llm is not None:
            llm = self._llm
            confirm = lambda flag, ev: llm.confirm_flag(document, flag, ev)  # noqa: E731
        profile = classify(document, facts, context, confirm)
        packs = self._rulepacks.list_packs()
        selected = select_rules(packs, profile, context, rule_ids)
        findings = evaluate_all(
            selected, document, facts, profile, context, self._llm, self._checklist
        )
        report = aggregate(findings, context, packs, profile, self._clock.now().isoformat())
        return CheckResult(report=report, document=document, facts=facts, profile=profile)
