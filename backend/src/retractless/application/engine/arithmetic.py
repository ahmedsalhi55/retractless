"""Arithmetic for integrity checks (GEN-AR-01/02, GEN-UN-01). Fixed constants, never the LLM."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from retractless.domain.facts import ResourceFigure

GRAMS_PER_TROY_OZ = 31.1035  # SPEC 12.3 (g -> troy oz)
LB_PER_TONNE = 2204.62262
GPT_PER_OZ_PER_TON = 34.2857  # SPEC 12.3: 1 oz/t ~ 34.2857 g/t
PPM_PER_GPT = 1.0  # SPEC 12.3: 1 ppm = 1 g/t


@dataclass(frozen=True)
class ContainedCheck:
    expected: float
    stated: float
    unit: str
    relative_error: float
    tolerance: float
    explanation: str

    @property
    def ok(self) -> bool:
        return abs(self.relative_error) <= self.tolerance


def _metal_tonnes(tonnes: float, grade: float, unit: str) -> float | None:
    """Tonnes of contained metal (or grams, for precious units, returned separately)."""
    factors = {"%": 1e-2, "ppm": 1e-6, "g/t": 1e-6, "ppb": 1e-9, "kg/t": 1e-3}
    factor = factors.get(unit)
    return tonnes * grade * factor if factor is not None else None


def expected_contained(figure: ResourceFigure) -> tuple[float, str] | None:
    """Expected contained metal in the figure's own contained unit, with the formula used."""
    if None in (figure.tonnes, figure.grade, figure.grade_unit, figure.contained_unit):
        return None
    tonnes, grade = float(figure.tonnes or 0), float(figure.grade or 0)
    unit, target = str(figure.grade_unit), str(figure.contained_unit)
    if unit in ("g/t", "ppm") and target == "oz":
        return tonnes * grade / GRAMS_PER_TROY_OZ, f"{tonnes:,.0f} t × {grade:g} {unit} ÷ 31.1035"
    metal_t = _metal_tonnes(tonnes, grade, unit)
    if metal_t is None:
        return None
    if target == "t":
        return metal_t, f"{tonnes:,.0f} t × {grade:g} {unit}"
    if target == "lb":
        return metal_t * LB_PER_TONNE, f"{tonnes:,.0f} t × {grade:g} {unit} × 2,204.62 lb/t"
    return None


def rounding_error(text: str | None) -> float:
    """Relative half-unit of the last shown digit: '2.1 Mt' -> 0.05/2.1, '365,000' -> 500/365000."""
    number = re.search(r"\d[\d,]*(?:\.\d+)?", text or "")
    if number is None:
        return 0.0
    raw = number.group(0).replace(",", "")
    shown = float(raw)
    if shown == 0:
        return 0.0
    if "." in raw:
        unit = 10.0 ** -len(raw.split(".")[1])
    else:  # trailing zeros are ambiguous: assume at least 3 significant figures
        significant = max(len(raw.rstrip("0")), min(3, len(raw)))
        unit = 10.0 ** (len(raw) - significant)
    return (unit / 2) / shown


def check_contained(
    figure: ResourceFigure, tolerance_pct: float, use_rounding: bool
) -> ContainedCheck | None:
    result = expected_contained(figure)
    if result is None or not figure.contained:
        return None
    expected, formula = result
    error = (figure.contained - expected) / expected if expected else 0.0
    tolerance = tolerance_pct / 100
    if use_rounding:
        grade_text = figure.grade_text or (
            f"{figure.grade:g}" if figure.grade is not None else None
        )
        rounding = sum(
            rounding_error(text) for text in (figure.tonnes_text, grade_text, figure.contained_text)
        )
        tolerance = max(tolerance, rounding)
    unit = figure.contained_unit or ""
    explanation = (
        f"{formula} = {expected:,.0f} {unit}; stated {figure.contained:,.0f} {unit} "
        f"({error:+.1%}, allowed ±{tolerance:.1%})"
    )
    return ContainedCheck(expected, figure.contained, unit, error, tolerance, explanation)


def sum_check(total: float, parts: Sequence[float], tolerance: float) -> tuple[bool, float]:
    expected = sum(parts)
    if not expected:
        return True, 0.0
    error = (total - expected) / expected
    return abs(error) <= tolerance, error


def significant_digits(text: str) -> int:
    number = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    if number is None:
        return 0
    raw = number.group(0).replace(",", "")
    if "." in raw:
        return len(raw.replace(".", "").lstrip("0"))
    return len(raw.lstrip("0").rstrip("0"))
