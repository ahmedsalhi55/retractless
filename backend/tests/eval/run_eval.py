"""Evaluation report (spec 14.5): per-rule recall on fail fixtures, false-positive rate on pass
fixtures and clean controls, needs_review rate. ``--check-baseline`` exits 1 if any rule's recall
drops below tests/eval/baseline.json. LLM-only rules are measured only when recordings exist.

Usage:
  uv run python -m tests.eval.run_eval [--check-baseline] [--update-baseline] [--summary-file F]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from retractless.application.ports import MissingRecordingError
from retractless.domain.findings import FindingStatus
from retractless.domain.rules import CheckKind, Rule
from tests.golden.golden import deterministic_fails, load_cases, raised, run_case
from tests.rules.test_rule_fixtures import REPOSITORY, evaluate_fixture, replay_evaluator

HERE = Path(__file__).parent
BASELINE = HERE / "baseline.json"
OUTPUT = HERE / "output"
TARGET_RECALL = 0.9


@dataclass
class RuleScore:
    rule_id: str
    kind: str
    measured: bool
    fail_fixtures: int = 0
    caught: int = 0
    pass_fixtures: int = 0
    false_positives: int = 0
    needs_review: int = 0

    @property
    def recall(self) -> float | None:
        return self.caught / self.fail_fixtures if self.measured and self.fail_fixtures else None


def _status(rule: Rule, fixture_index: int, kind: str) -> FindingStatus | None:
    fixtures = rule.fixtures.fail if kind == "fail" else rule.fixtures.pass_
    fixture = fixtures[fixture_index]
    try:
        llm = replay_evaluator() if rule.check.kind in (CheckKind.LLM, CheckKind.HYB) else None
        return evaluate_fixture(rule, fixture, llm)
    except MissingRecordingError:
        return None


def score_rule(rule: Rule) -> RuleScore:
    score = RuleScore(rule.id, rule.check.kind.value, measured=True)
    for kind, fixtures in (("fail", rule.fixtures.fail), ("pass", rule.fixtures.pass_)):
        for index, fixture in enumerate(fixtures):
            status = _status(rule, index, kind)
            if status is None:
                score.measured = False
                return score
            expected = fixture.expect or (
                FindingStatus.FAIL if kind == "fail" else FindingStatus.PASS
            )
            score.needs_review += status is FindingStatus.NEEDS_REVIEW
            if kind == "fail":
                score.fail_fixtures += 1
                score.caught += status is expected
            else:
                score.pass_fixtures += 1
                score.false_positives += status is FindingStatus.FAIL
    return score


def golden_summary() -> dict[str, object]:
    cases = load_cases()
    controls = [c for c in cases if c.clean]
    positives = [c for c in cases if not c.clean]
    fp_controls = [c.id for c in controls if deterministic_fails(run_case(c))]
    expected = sum(len(c.expected) for c in positives)
    found = sum(len(set(c.expected) & raised(run_case(c))) for c in positives)
    return {
        "cases": len(cases),
        "synthetic": sum(c.source == "synthetic" for c in cases),
        "clean_controls": len(controls),
        "clean_controls_with_fail": fp_controls,
        "false_positive_rate_controls": len(fp_controls) / len(controls) if controls else None,
        "expected_rule_hits": expected,
        "found_rule_hits": found,
        "golden_recall": found / expected if expected else None,
    }


def build_report() -> dict[str, object]:
    rules = [r for p in REPOSITORY.list_packs() for r in p.rules if r.enabled]
    scores = [score_rule(r) for r in rules]
    measured = [s for s in scores if s.measured]
    evaluations = sum(s.fail_fixtures + s.pass_fixtures for s in measured)
    return {
        "rules_enabled": len(rules),
        "rules_measured": len(measured),
        "rules_not_measured_no_recordings": [s.rule_id for s in scores if not s.measured],
        "mean_recall": sum(s.recall or 0 for s in measured) / len(measured) if measured else None,
        "rules_below_target": [s.rule_id for s in measured if (s.recall or 0) < TARGET_RECALL],
        "false_positive_rate_pass_fixtures": sum(s.false_positives for s in measured)
        / max(1, sum(s.pass_fixtures for s in measured)),
        "needs_review_rate": sum(s.needs_review for s in measured) / max(1, evaluations),
        "golden": golden_summary(),
        "per_rule": [asdict(s) | {"recall": s.recall} for s in scores],
    }


def markdown(report: dict[str, object]) -> str:
    golden = report["golden"]
    assert isinstance(golden, dict)
    lines = [
        "# Retractless eval report",
        "",
        f"- Rules enabled: {report['rules_enabled']}; measured: {report['rules_measured']} "
        f"(LLM-only rules need recordings: {len(report['rules_not_measured_no_recordings'])})",  # type: ignore[arg-type]
        f"- Mean recall on fail fixtures: {report['mean_recall']:.3f} (target ≥ {TARGET_RECALL} per rule)",
        f"- Rules below target: {', '.join(report['rules_below_target']) or 'none'}",  # type: ignore[arg-type]
        f"- False-positive rate on pass fixtures: {report['false_positive_rate_pass_fixtures']:.3f}",
        f"- needs_review rate (measured fixtures): {report['needs_review_rate']:.3f}",
        f"- Golden set: {golden['cases']} cases ({golden['synthetic']} synthetic), recall "
        f"{golden['golden_recall']:.3f}, clean-control FP rate {golden['false_positive_rate_controls']:.3f}",
        "",
        "| Rule | Kind | Recall | FP on pass fixtures | needs_review |",
        "|---|---|---|---|---|",
    ]
    for row in report["per_rule"]:  # type: ignore[attr-defined]
        recall = "n/a (no recording)" if row["recall"] is None else f"{row['recall']:.2f}"
        lines.append(
            f"| {row['rule_id']} | {row['kind']} | {recall} | {row['false_positives']} | "
            f"{row['needs_review']} |"
        )
    return "\n".join(lines) + "\n"


def recall_drops(report: dict[str, object], baseline: dict[str, float]) -> list[str]:
    current = {row["rule_id"]: row["recall"] for row in report["per_rule"]}  # type: ignore[attr-defined]
    return [
        rule_id
        for rule_id, old in baseline.items()
        if current.get(rule_id) is not None and current[rule_id] + 1e-9 < old
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-baseline", action="store_true")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--summary-file")
    args = parser.parse_args(argv)
    report = build_report()
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    text = markdown(report)
    (OUTPUT / "report.md").write_text(text, encoding="utf-8")
    if args.summary_file:
        with open(args.summary_file, "a", encoding="utf-8") as handle:
            handle.write(text)
    print(text.split("\n| Rule")[0])
    per_rule = {
        row["rule_id"]: row["recall"]
        for row in report["per_rule"]  # type: ignore[attr-defined]
        if row["recall"] is not None
    }
    if args.update_baseline:
        BASELINE.write_text(json.dumps(per_rule, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Baseline updated: {BASELINE}")
    if args.check_baseline and BASELINE.is_file():
        drops = recall_drops(report, json.loads(BASELINE.read_text(encoding="utf-8")))
        if drops:
            print(f"Recall dropped versus baseline for: {', '.join(drops)}", file=sys.stderr)
            return 1
        print("Recall is at or above the baseline for every measured rule.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
