"""Golden cases (spec 14.4): expected rules are raised; clean controls have no deterministic fail."""

from __future__ import annotations

import pytest

from tests.golden.golden import deterministic_fails, load_cases, raised, run_case

CASES = load_cases()


@pytest.mark.parametrize("case", [c for c in CASES if not c.clean], ids=lambda c: c.id)
def test_expected_rules_are_raised(case) -> None:  # type: ignore[no-untyped-def]
    assert set(case.expected) - raised(run_case(case)) == set()


@pytest.mark.parametrize("case", [c for c in CASES if c.clean], ids=lambda c: c.id)
def test_clean_controls_have_no_fail(case) -> None:  # type: ignore[no-untyped-def]
    assert deterministic_fails(run_case(case)) == set()


def test_golden_set_is_labelled_synthetic_until_real_cases_are_added() -> None:
    assert {c.source for c in CASES} <= {"synthetic", "real"}
    assert sum(c.clean for c in CASES) >= 5
