"""Facts produced by deterministic detectors (spec 6.2). Every fact carries its source span."""

from __future__ import annotations

from typing import Literal

from retractless.domain.document import Frozen, Span


class Fact(Frozen):
    span: Span
    text: str


class GradeInterval(Fact):
    """An assay grade, optionally with an interval width (``width`` is None for grab samples)."""

    value: float
    unit: str  # normalized: g/t, %, ppm, ppb, oz/t
    element: str  # e.g. Au, Cu, Li2O, AuEq
    width: float | None = None
    width_unit: str | None = None  # m or ft
    is_true_width: bool | None = None
    width_note: str | None = None  # the true-width / core-length wording found
    hole_id: str | None = None
    source: Literal["text", "table"] = "text"


class MetalEquivalent(Fact):
    label: str  # as written, e.g. "AuEq", "copper-equivalent"
    base_element: str  # Au, Cu, ...
    value: float | None = None
    unit: str | None = None
    is_cutoff: bool = False  # "0.45 g/t AuEq cut-off" is a threshold, not a disclosed grade


ResourceKind = Literal["resource", "reserve", "unknown"]


class ResourceFigure(Fact):
    category: str  # measured, indicated, inferred, measured_indicated, mii, proven, probable,
    # proven_probable, total, unspecified
    category_text: str
    kind: ResourceKind
    tonnes: float | None = None  # always converted to tonnes
    tonnes_text: str | None = None
    grade: float | None = None
    grade_text: str | None = None
    grade_unit: str | None = None
    element: str | None = None
    contained: float | None = None  # in contained_unit (oz, lb or t)
    contained_unit: str | None = None
    contained_text: str | None = None
    source: Literal["text", "table"] = "text"
    block_id: str | None = None


class QPMention(Fact):
    kind: Literal["qp", "cp"]
    name: str | None = None
    designation: str | None = None
    relationship: str | None = None
    role: str | None = None  # prepared / supervised / approved / reviewed ...
    professional_org: str | None = None
    block_id: str | None = None


class LabMention(Fact):
    name: str
    location: str | None = None
    relationship: str | None = None


class MoneyFigure(Fact):
    amount: float
    currency: str | None = None
    context: str | None = None  # the nearby wording that set context_kind
    context_kind: Literal["in_situ_value", "price", "economic", "other"] = "other"


class EconomicTerm(Fact):
    term: str  # npv, irr, payback, after_tax, pre_tax, capex, opex, aisc, cash_flow, lom, ...


class StudyMention(Fact):
    study: Literal["pea", "scoping", "pfs", "fs", "production_decision"]


class CodeMention(Fact):
    code: str  # NI 43-101, JORC, SAMREC, S-K 1300, PERC, CIM, historical, non_compliant


class DateMention(Fact):
    kind: Literal["effective", "other"]
    date_text: str


class DrillTableColumns(Fact):
    block_id: str
    columns: list[str]  # canonical names: hole_id, easting, northing, elevation, dip, azimuth,
    # from, to, width, depth, end_of_hole, grade
    header: list[str]
    row_count: int


class Phrase(Fact):
    """A term-of-art or wording hit (promotional, forward-looking, adjacent property, ...)."""

    category: str
    term: str


class ExplorationTargetFigure(Fact):
    tonnes_low: float | None = None
    tonnes_high: float | None = None
    grade_low: float | None = None
    grade_high: float | None = None
    grade_unit: str | None = None
    element: str | None = None

    @property
    def has_tonnes_range(self) -> bool:
        return self.tonnes_low is not None and self.tonnes_high is not None

    @property
    def has_grade_range(self) -> bool:
        return self.grade_low is not None and self.grade_high is not None


class UnitMention(Fact):
    unit: str  # normalized
    raw: str
    dimension: Literal["grade", "mass", "metal", "length"]


class Facts(Frozen):
    """All detector output for one document."""

    grade_intervals: tuple[GradeInterval, ...] = ()
    metal_equivalents: tuple[MetalEquivalent, ...] = ()
    resource_figures: tuple[ResourceFigure, ...] = ()
    qp_mentions: tuple[QPMention, ...] = ()
    lab_mentions: tuple[LabMention, ...] = ()
    money_figures: tuple[MoneyFigure, ...] = ()
    economic_terms: tuple[EconomicTerm, ...] = ()
    study_mentions: tuple[StudyMention, ...] = ()
    code_mentions: tuple[CodeMention, ...] = ()
    date_mentions: tuple[DateMention, ...] = ()
    drill_tables: tuple[DrillTableColumns, ...] = ()
    phrases: tuple[Phrase, ...] = ()
    exploration_targets: tuple[ExplorationTargetFigure, ...] = ()
    units: tuple[UnitMention, ...] = ()

    def phrases_in(self, *categories: str) -> list[Phrase]:
        return [p for p in self.phrases if p.category in categories]
