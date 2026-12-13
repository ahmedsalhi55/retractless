"""M3: the CLI prints a findings table; renderers produce JSON and HTML."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from retractless.interface.cli import main

RELEASE = (
    "# Acme Intersects 12.4 g/t Au over 3.0 m\n\n"
    "Acme's world-class project: hole AB-25-01 intersected 12.4 g/t Au over 3.0 m.\n"
)


@pytest.fixture
def release(tmp_path: Path) -> Path:
    path = tmp_path / "draft.md"
    path.write_text(RELEASE, encoding="utf-8")
    return path


def test_cli_prints_findings_table(release: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(release), "--regime", "ca", "--no-llm"]) == 0
    out = capsys.readouterr().out
    assert "ITEM    SEV     RULE" in out
    assert "CONFIRM MUST    CA-QP-01" in out  # unproven rule: listed for the user to confirm
    assert re.search(r"PROBLEM \w+ +CA-LN-02", out)  # proven rule: a likely problem
    assert "not a compliance opinion" in out
    assert "Retractless is a pre-check tool" in out


def test_cli_json_and_html(release: Path, tmp_path: Path) -> None:
    assert main(["check", str(release), "--format", "json", "-o", str(tmp_path / "r.json")]) == 0
    payload = json.loads((tmp_path / "r.json").read_text())
    assert payload["report"]["findings"]
    assert payload["document"]["text"].startswith("Acme Intersects")
    assert main(["check", str(release), "--format", "html", "-o", str(tmp_path / "r.html")]) == 0
    html = (tmp_path / "r.html").read_text()
    assert '<mark class="problem">' in html
    assert "Likely problems (" in html
    assert "To confirm (" in html
    assert "Retractless is a pre-check tool" in html


def test_cli_unsupported_file(tmp_path: Path) -> None:
    path = tmp_path / "x.xls"
    path.write_bytes(b"0")
    assert main(["check", str(path)]) == 2


def test_cli_validate_rules(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate-rules"]) == 0
    assert "ca-ni43101-2016" in capsys.readouterr().out


def test_cli_strict_shows_raw_rule_results(
    release: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", str(release), "--regime", "ca", "--no-llm", "--strict"]) == 0
    out = capsys.readouterr().out
    assert "PROBLEM MUST    CA-QP-01" in out
