"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from retractless.infrastructure.rulepacks.yaml_repository import (
    DEFAULT_ROOT,
    YamlRulePackRepository,
)


@pytest.fixture(scope="session")
def repository() -> YamlRulePackRepository:
    return YamlRulePackRepository(DEFAULT_ROOT)


@pytest.fixture(scope="session")
def rulepacks_root() -> Path:
    return DEFAULT_ROOT
