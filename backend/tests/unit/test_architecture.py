"""M0: enforce the clean-architecture dependency rule (spec 5.1)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import retractless

PACKAGE_ROOT = Path(retractless.__file__).parent
FORBIDDEN = {
    "domain": ("retractless.application", "retractless.infrastructure", "retractless.interface"),
    "application": ("retractless.infrastructure", "retractless.interface"),
    "infrastructure": ("retractless.interface",),
}
DOMAIN_FORBIDDEN_STDLIB = ("os", "pathlib", "logging", "socket", "httpx", "yaml", "fastapi")


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_does_not_import_outer_layers(layer: str) -> None:
    offenders = [
        f"{path.relative_to(PACKAGE_ROOT)} imports {name}"
        for path in (PACKAGE_ROOT / layer).rglob("*.py")
        for name in _imports(path)
        if name.startswith(FORBIDDEN[layer])
    ]
    assert offenders == []


def test_domain_is_pure() -> None:
    offenders = [
        f"{path.name} imports {name}"
        for path in (PACKAGE_ROOT / "domain").rglob("*.py")
        for name in _imports(path)
        if name.split(".")[0] in DOMAIN_FORBIDDEN_STDLIB
    ]
    assert offenders == []
