"""M9: privacy hardening - logs carry metadata only; nothing is stored; no provider by default."""

from __future__ import annotations

import io
import logging
from pathlib import Path

import pytest

from retractless.infrastructure.llm.cache import InMemoryLLMCache
from retractless.infrastructure.llm.factory import cache_from_env, llm_evaluator_from_env
from retractless.interface.cli import main
from retractless.interface.logging_setup import MetadataOnlyFormatter, configure_logging

SECRET = "Hole SECRET-77 intersected 99.9 g/t Au over 3.0 m."


def test_formatter_drops_arguments_and_unknown_fields() -> None:
    record = logging.makeLogRecord(
        {
            "msg": "event %s",
            "args": (SECRET,),
            "levelname": "INFO",
            "name": "retractless",
            "text": SECRET,
            "rule_id": "CA-QP-01",
        }
    )
    output = MetadataOnlyFormatter().format(record)
    assert "SECRET-77" not in output
    assert "CA-QP-01" in output


def test_cli_logs_contain_no_document_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RETRACTLESS_LOG_LEVEL", "DEBUG")
    draft = tmp_path / "draft.txt"
    draft.write_text(SECRET, encoding="utf-8")
    stream = io.StringIO()
    configure_logging("DEBUG")
    logging.getLogger("retractless").handlers[0].setStream(stream)  # type: ignore[attr-defined]
    assert main(["check", str(draft), "-o", str(tmp_path / "r.json"), "--format", "json"]) == 0
    logs = stream.getvalue() + capsys.readouterr().err
    assert "rule_evaluated" in logs
    assert "SECRET-77" not in logs
    assert "99.9" not in logs


def test_defaults_send_nothing_and_store_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("RETRACTLESS_LLM_PROVIDER", "RETRACTLESS_LLM_CACHE_DIR"):
        monkeypatch.delenv(name, raising=False)
    assert llm_evaluator_from_env() is None
    assert isinstance(cache_from_env(), InMemoryLLMCache)


def test_unknown_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RETRACTLESS_LLM_PROVIDER", "somewhere-else")
    with pytest.raises(ValueError, match="unknown"):
        llm_evaluator_from_env()


def test_cli_check_writes_no_files_besides_the_report(tmp_path: Path) -> None:
    draft = tmp_path / "draft.txt"
    draft.write_text(SECRET, encoding="utf-8")
    main(["check", str(draft), "-o", str(tmp_path / "r.html"), "--format", "html"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["draft.txt", "r.html"]
