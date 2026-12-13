"""Loads versioned rule packs from YAML; validates every file against ``schema.json`` (spec 8)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from retractless.domain.rules import Rule, RulePack

SCHEMA_PATH = Path(__file__).with_name("schema.json")
DEFAULT_ROOT = Path(__file__).resolve().parents[4] / "rulepacks"


class RulePackError(ValueError):
    """A rule pack or rule file is invalid. The message always names the file."""


@cache
def _schema() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return loaded


def _validator(definition: str) -> Draft202012Validator:
    schema = {**_schema(), "$ref": f"#/$defs/{definition}"}
    return Draft202012Validator(schema)


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RulePackError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise RulePackError(f"{path}: expected a mapping at the top level")
    return data


def _where(path: Iterable[object]) -> str:
    return "/".join(map(str, path)) or "<root>"


def _validate(path: Path, data: dict[str, Any], definition: str) -> None:
    errors = sorted(_validator(definition).iter_errors(data), key=lambda e: list(e.path))
    if errors:
        details = "; ".join(f"{_where(e.path)}: {e.message}" for e in errors)
        raise RulePackError(f"{path}: schema validation failed: {details}")


def _normalize_fixtures(data: dict[str, Any]) -> dict[str, Any]:
    fixtures = data.get("fixtures") or {}
    normalized = {
        key: [item if isinstance(item, dict) else {"text": item} for item in fixtures.get(key, [])]
        for key in ("fail", "pass")
    }
    return {**data, "fixtures": normalized}


def load_rule(path: Path, pack: RulePack) -> Rule:
    data = _read_yaml(path)
    _validate(path, data, "rule")
    if path.stem != data["id"]:
        raise RulePackError(f"{path}: file name must equal the rule id {data['id']!r}")
    source = pack.source(data["source_id"])
    if source is None:
        raise RulePackError(f"{path}: unknown source_id {data['source_id']!r} for pack {pack.id}")
    prompt = data.get("check", {}).get("llm_prompt")
    if prompt and not (path.parent.parent / prompt).is_file():
        raise RulePackError(f"{path}: llm_prompt file {prompt!r} does not exist")
    try:
        return Rule.model_validate(
            {**_normalize_fixtures(data), "pack_id": pack.id, "source_url": source.url}
        )
    except ValidationError as exc:
        raise RulePackError(f"{path}: {exc}") from exc


def load_pack(directory: Path) -> RulePack:
    pack_file = directory / "pack.yaml"
    data = _read_yaml(pack_file)
    _validate(pack_file, data, "pack")
    if data["id"] != directory.name:
        raise RulePackError(f"{pack_file}: pack id must equal its folder name {directory.name!r}")
    try:
        pack = RulePack.model_validate(data)
    except ValidationError as exc:
        raise RulePackError(f"{pack_file}: {exc}") from exc
    rule_files = sorted((directory / "rules").glob("*.yaml"))
    rules = [load_rule(path, pack) for path in rule_files]
    _check_unique((rule.id for rule in rules), str(directory))
    return pack.model_copy(update={"rules": rules})


def _check_unique(ids: Iterable[str], where: str) -> None:
    seen: set[str] = set()
    for rule_id in ids:
        if rule_id in seen:
            raise RulePackError(f"{where}: duplicate rule id {rule_id}")
        seen.add(rule_id)


class YamlRulePackRepository:
    """Implements the ``RulePackRepository`` port over a directory of pack folders."""

    def __init__(self, root: Path | None = None) -> None:
        env_root = os.environ.get("RETRACTLESS_RULEPACKS_DIR")
        self._root = root or (Path(env_root) if env_root else DEFAULT_ROOT)
        self._packs: list[RulePack] | None = None

    @property
    def root(self) -> Path:
        return self._root

    def list_packs(self) -> list[RulePack]:
        if self._packs is None:
            directories = sorted(p for p in self._root.iterdir() if (p / "pack.yaml").is_file())
            packs = [load_pack(directory) for directory in directories]
            _check_unique((r.id for p in packs for r in p.rules), str(self._root))
            self._packs = packs
        return list(self._packs)

    def get_pack(self, pack_id: str) -> RulePack:
        for pack in self.list_packs():
            if pack.id == pack_id:
                return pack
        raise KeyError(pack_id)

    def read_prompt(self, pack_id: str, relative_path: str) -> str:
        path = (self._root / pack_id / relative_path).resolve()
        if not path.is_relative_to((self._root / pack_id).resolve()):
            raise RulePackError(f"prompt path escapes the pack folder: {relative_path}")
        return path.read_text(encoding="utf-8")
