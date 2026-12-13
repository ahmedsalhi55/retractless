"""M0: rule packs load and validate; invalid YAML or schema violations fail loudly."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from retractless.domain.rules import CheckKind, PackStatus, Severity
from retractless.infrastructure.rulepacks.yaml_repository import (
    RulePackError,
    YamlRulePackRepository,
)

VALID_RULE = """\
id: CA-QP-09
title: Example rule for loader tests
source_ref: "NI 43-101 s.3.1"
source_id: NI43101
severity: must_fix
enabled: false
applies_when:
  regime: [CA]
  profile_any: [scientific_technical]
check:
  kind: deterministic
  evaluator: qp_named_with_relationship
message: "An example message for the loader tests."
"""


def _make_pack(tmp_path: Path, rule_text: str, rule_name: str = "CA-QP-09.yaml") -> Path:
    root = tmp_path / "packs"
    pack = root / "ca-test"
    (pack / "rules").mkdir(parents=True)
    (pack / "pack.yaml").write_text(
        "id: ca-test\nregime: CA\ntitle: Test pack\nversion: 1.0.0\nstatus: in_force\n"
        "sources:\n  - id: NI43101\n    title: NI 43-101\n    url: https://example.org/ni43101.pdf\n",
        encoding="utf-8",
    )
    (pack / "rules" / rule_name).write_text(rule_text, encoding="utf-8")
    return root


def test_all_shipped_packs_load(repository: YamlRulePackRepository) -> None:
    packs = {pack.id: pack for pack in repository.list_packs()}
    assert {"ca-ni43101-2016", "au-asx-ch5-jorc2012", "common-integrity"} <= set(packs)
    assert packs["ca-ni43101-2016"].status is PackStatus.IN_FORCE
    rule_ids = {rule.id for pack in packs.values() for rule in pack.rules}
    assert {"CA-QP-01", "CA-RD-04", "CA-MR-03", "AU-ET-01", "GEN-AR-01"} <= rule_ids


def test_sample_rule_fields(repository: YamlRulePackRepository) -> None:
    rule = next(r for r in repository.get_pack("ca-ni43101-2016").rules if r.id == "CA-QP-01")
    assert rule.severity is Severity.MUST
    assert rule.check.kind is CheckKind.HYB
    assert rule.source_url is not None
    assert rule.source_url.startswith("https://")
    assert len(rule.fixtures.fail) >= 3
    assert len(rule.fixtures.pass_) >= 3
    assert "qualified person" in repository.read_prompt("ca-ni43101-2016", "prompts/CA-QP-01.md")


def test_valid_temp_pack_loads(tmp_path: Path) -> None:
    repo = YamlRulePackRepository(_make_pack(tmp_path, VALID_RULE))
    assert [r.id for r in repo.get_pack("ca-test").rules] == ["CA-QP-09"]


def test_yaml_syntax_error_fails(tmp_path: Path) -> None:
    broken = VALID_RULE + "applies_when: [unclosed\n"
    with pytest.raises(RulePackError, match="invalid YAML"):
        YamlRulePackRepository(_make_pack(tmp_path, broken)).list_packs()


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("severity: must_fix", "severity: critical", "severity"),
        ('source_ref: "NI 43-101 s.3.1"\n', "", "source_ref"),
        ("regime: [CA]", "regime: [US]", "regime"),
        ("profile_any: [scientific_technical]", "profile_any: [made_up_flag]", "profile_any"),
        ("  evaluator: qp_named_with_relationship\n", "", "evaluator"),
        ("enabled: false", "enabled: true", "fixtures"),
        ("source_id: NI43101", "source_id: NOPE", "unknown source_id"),
    ],
)
def test_schema_violations_fail(tmp_path: Path, old: str, new: str, error: str) -> None:
    assert old in VALID_RULE
    with pytest.raises(RulePackError, match=error):
        YamlRulePackRepository(_make_pack(tmp_path, VALID_RULE.replace(old, new))).list_packs()


def test_enabled_rule_needs_three_fail_and_three_pass_fixtures(tmp_path: Path) -> None:
    two_each = VALID_RULE.replace("enabled: false", "enabled: true") + (
        "fixtures:\n  fail: [a, b, c]\n  pass: [d, e]\n"
    )
    with pytest.raises(RulePackError, match="pass"):
        YamlRulePackRepository(_make_pack(tmp_path, two_each)).list_packs()


def test_file_name_must_match_rule_id(tmp_path: Path) -> None:
    with pytest.raises(RulePackError, match="file name"):
        YamlRulePackRepository(_make_pack(tmp_path, VALID_RULE, "OTHER.yaml")).list_packs()


def test_missing_prompt_file_fails(tmp_path: Path) -> None:
    text = VALID_RULE.replace(
        "  evaluator: qp_named_with_relationship\n",
        "  evaluator: qp_named_with_relationship\n  llm_prompt: prompts/missing.md\n",
    )
    with pytest.raises(RulePackError, match="llm_prompt"):
        YamlRulePackRepository(_make_pack(tmp_path, text)).list_packs()


def test_shipped_packs_copy_still_valid(tmp_path: Path, rulepacks_root: Path) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(rulepacks_root, copy)
    assert YamlRulePackRepository(copy).list_packs()
