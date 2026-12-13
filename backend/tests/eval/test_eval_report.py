"""M8: the eval report is generated and the baseline gate works."""

from __future__ import annotations

from tests.eval.run_eval import build_report, markdown, recall_drops


def test_eval_report_and_baseline_gate() -> None:
    report = build_report()
    assert report["rules_measured"]
    assert report["mean_recall"] is not None
    text = markdown(report)
    assert "| Rule | Kind | Recall |" in text
    measured = {
        row["rule_id"]: row["recall"]
        for row in report["per_rule"]  # type: ignore[attr-defined]
        if row["recall"] is not None
    }
    assert recall_drops(report, measured) == []
    some_rule = next(iter(measured))
    assert recall_drops(report, {some_rule: 2.0}) == [some_rule]
