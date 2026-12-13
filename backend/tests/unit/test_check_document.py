"""Pipeline steps of the CheckDocument use case (spec 7) and evaluator registry consistency."""

from __future__ import annotations

from datetime import UTC, datetime

from retractless.application.check_document import (
    CheckDocument,
    aggregate,
    combine,
    summary_text,
)
from retractless.application.engine.evaluators import REGISTRY
from retractless.application.questions import context_from_answers
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile
from retractless.domain.rules import CheckKind
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

REPO = YamlRulePackRepository()


class Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def _finding(
    status: FindingStatus, severity: str = "must_fix", rule_id: str = "X-AA-01"
) -> Finding:
    return Finding(rule_id=rule_id, status=status, severity=severity, message="m")


def test_every_rule_evaluator_is_registered_and_every_evaluator_is_used() -> None:
    rules = [r for p in REPO.list_packs() for r in p.rules]
    used = {r.check.evaluator for r in rules if r.check.evaluator}
    assert used <= set(REGISTRY)
    assert set(REGISTRY) <= used
    for rule in rules:
        if rule.check.kind in (CheckKind.DET, CheckKind.HYB, CheckKind.STYLE):
            assert rule.check.evaluator, rule.id


def test_combine_never_silently_passes() -> None:
    merged = combine(_finding(FindingStatus.FAIL), _finding(FindingStatus.PASS))
    assert merged.status is FindingStatus.NEEDS_REVIEW
    assert combine(_finding(FindingStatus.NEEDS_REVIEW), _finding(FindingStatus.FAIL)).status is (
        FindingStatus.FAIL
    )


def test_summary_never_says_compliant() -> None:
    clean = summary_text([_finding(FindingStatus.PASS)])
    assert clean.startswith(
        "No open items from the 1 check that applied; 1 requirement was found in the draft."
    )
    assert "not a compliance opinion" in clean
    assert "compliant" not in clean.replace("compliance", "")


def test_aggregate_sorts_by_checklist_category_then_severity() -> None:
    findings = [
        _finding(FindingStatus.FAIL, "check", "C-AA-01"),
        _finding(FindingStatus.PASS, "must_fix", "A-AA-02"),
        _finding(FindingStatus.FAIL, "must_fix", "A-AA-03"),
        _finding(FindingStatus.NEEDS_REVIEW, "should_fix", "B-AA-01"),
        _finding(FindingStatus.NA, "must_fix", "A-AA-04"),
    ]
    report = aggregate(findings, context_from_answers({}), REPO.list_packs(), ContentProfile(), "t")
    assert [f.rule_id for f in report.findings] == [
        "A-AA-03",  # likely problem, must fix
        "C-AA-01",  # likely problem, check
        "B-AA-01",  # to confirm
        "A-AA-02",  # found
        "A-AA-04",  # not applicable
    ]
    assert report.counts_by_category == {
        "problem": 2,
        "confirm": 1,
        "found": 1,
        "not_applicable": 1,
    }
    assert report.checks_applied == 4
    assert report.counts_by_status == {"fail": 2, "pass": 1, "needs_review": 1, "not_applicable": 1}


def test_fail_and_review_findings_always_have_evidence() -> None:
    document = parse_text(
        "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m. Indicated Mineral Resources are "
        "2.0 Mt at 1.1 g/t Au. The PEA shows an NPV of US$450M."
    )
    result = CheckDocument(REPO, Clock()).execute(
        document, context_from_answers({"regime": "both"})
    )
    open_items = [
        f
        for f in result.report.findings
        if f.status in (FindingStatus.FAIL, FindingStatus.NEEDS_REVIEW)
    ]
    assert open_items
    for finding in open_items:
        assert finding.evidence, finding.rule_id
        for ev in finding.evidence:
            assert document.text[ev.start : ev.end] == ev.quote


def test_llm_rules_need_review_without_provider() -> None:
    document = parse_text("Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m.")
    result = CheckDocument(REPO, Clock()).execute(
        document, context_from_answers({"regime": "ca"}), rule_ids={"CA-DV-01"}
    )
    [finding] = result.report.findings
    assert finding.status is FindingStatus.NEEDS_REVIEW
    assert "not configured" in finding.notes[0]


def test_requires_any_makes_rule_not_applicable() -> None:
    document = parse_text("Hole AB-25-01 returned 1.1 g/t Au over 6 m.")
    result = CheckDocument(REPO, Clock()).execute(
        document, context_from_answers({"regime": "au"}), rule_ids={"AU-ER-07"}
    )
    assert result.report.findings[0].status is FindingStatus.NA


def test_ai_checked_rules_have_a_plain_language_requirement() -> None:
    for rule in (r for p in REPO.list_packs() for r in p.rules):
        if rule.check.kind is CheckKind.LLM:
            assert rule.requirement, rule.id


def test_summary_says_when_no_technical_content_was_recognized() -> None:
    text = summary_text([_finding(FindingStatus.PASS)], technical=False)
    assert "No scientific or technical content" in text
    assert "No issues found" not in text
    assert "not a compliance opinion" in text


def test_summary_plurals() -> None:
    text = summary_text(
        [
            _finding(FindingStatus.FAIL),
            _finding(FindingStatus.NEEDS_REVIEW),
            _finding(FindingStatus.NEEDS_REVIEW),
        ]
    )
    assert text.startswith(
        "1 likely problem and 2 items to confirm from the 3 checks that applied."
    )


def test_informal_gold_claim_is_treated_as_technical() -> None:
    document = parse_text("hi we fing 3kg of gold in a river")
    result = CheckDocument(REPO, Clock()).execute(document, context_from_answers({"regime": "ca"}))
    statuses = {f.rule_id: f.status for f in result.report.findings}
    assert statuses["CA-QP-01"] is FindingStatus.FAIL
    assert "No issues found" not in result.report.summary


# --- checklist mode -------------------------------------------------------------------------

NO_QP_TEXT = "Acme's world-class project: hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."


def _checklist(text: str, llm=None):  # type: ignore[no-untyped-def]
    result = CheckDocument(REPO, Clock(), llm, checklist=True).execute(
        parse_text(text), context_from_answers({"regime": "ca"})
    )
    return {f.rule_id: f for f in result.report.findings}, result.report


def test_checklist_lists_unproven_rule_failures_to_confirm() -> None:
    findings, report = _checklist(NO_QP_TEXT)
    qp = findings["CA-QP-01"]
    assert qp.status is FindingStatus.NEEDS_REVIEW
    assert qp.category.value == "confirm"
    assert qp.missing_items  # what to confirm is kept
    assert "not yet proven reliable" in qp.notes[-1]
    assert findings["CA-LN-02"].category.value == "problem"  # proven rule
    assert "likely problem" in report.summary


def test_checklist_keeps_a_failure_the_ai_confirmed() -> None:
    from retractless.application.engine.llm_evaluator import LLMEvaluator
    from retractless.infrastructure.llm.cache import InMemoryLLMCache
    from tests.support.fake_llm import ScriptedLLMClient

    client = ScriptedLLMClient(
        default={
            "verdict": "confirmed",
            "reason": "no QP",
            "quotes": [{"quote": NO_QP_TEXT, "reason": "r"}],
        }
    )
    evaluator = LLMEvaluator(client, REPO, InMemoryLLMCache(), judgments=False)
    findings, _ = _checklist(NO_QP_TEXT, evaluator)
    assert findings["CA-QP-01"].status is FindingStatus.FAIL
    assert findings["CA-QP-01"].ai_verdict == "confirmed"


def test_judgment_checks_not_run_are_to_read() -> None:
    findings, report = _checklist(NO_QP_TEXT)
    unread = [f for f in findings.values() if f.decided_by == "nobody"]
    assert unread
    assert all(f.category.value == "read" for f in unread)
    assert report.counts_by_category["read"] == len(unread)


def test_raw_mode_is_unchanged_for_rule_measurement() -> None:
    result = CheckDocument(REPO, Clock()).execute(
        parse_text(NO_QP_TEXT), context_from_answers({"regime": "ca"})
    )
    statuses = {f.rule_id: f.status for f in result.report.findings}
    assert statuses["CA-QP-01"] is FindingStatus.FAIL
