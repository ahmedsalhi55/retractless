"""Content profile flags (spec 10). Each flag keeps the evidence spans that set it."""

from __future__ import annotations

from enum import StrEnum

from retractless.domain.document import Frozen, Span


class Regime(StrEnum):
    CA = "CA"
    AU = "AU"


class ProfileFlag(StrEnum):
    SCIENTIFIC_TECHNICAL = "scientific_technical"
    EXPLORATION_INFO = "exploration_info"
    ASSAY_RESULTS = "assay_results"
    DRILLING_RESULTS = "drilling_results"
    RESOURCES = "resources"
    RESERVES = "reserves"
    ECONOMIC_ANALYSIS = "economic_analysis"
    PEA = "pea"
    SCOPING_STUDY = "scoping_study"
    PFS_FS_TERMS = "pfs_fs_terms"
    PRODUCTION_DECISION = "production_decision"
    EXPLORATION_TARGET = "exploration_target"
    HISTORICAL_ESTIMATE = "historical_estimate"
    FOREIGN_CODE_ESTIMATE = "foreign_code_estimate"
    METAL_EQUIVALENT = "metal_equivalent"
    VISUAL_ESTIMATE = "visual_estimate"
    PRODUCTION_TARGET = "production_target"
    FORECAST_FINANCIALS = "forecast_financials"
    ADJACENT_PROPERTY = "adjacent_property"
    PEER_COMPARISON = "peer_comparison"
    FORWARD_LOOKING = "forward_looking"
    TECHNICAL_REPORT_FILED = "technical_report_filed"
    STREAMLINED_CP_STATEMENT = "streamlined_cp_statement"
    HEADLINE_PRESENT = "headline_present"


class FlagEvidence(Frozen):
    spans: tuple[Span, ...]
    regimes: frozenset[Regime] | None = None  # None = the flag holds for every regime
    note: str | None = None
    # Set only by passing mentions (a study named, historical estimates mentioned without
    # figures). Rules still apply, but cannot fail on a weak flag alone.
    weak: bool = False


class ContentProfile(Frozen):
    flags: dict[ProfileFlag, FlagEvidence] = {}

    def has(self, flag: ProfileFlag, regime: Regime | None = None) -> bool:
        evidence = self.flags.get(flag)
        if evidence is None:
            return False
        if regime is None or evidence.regimes is None:
            return True
        return regime in evidence.regimes

    def spans(self, *flags: ProfileFlag) -> list[Span]:
        found: list[Span] = []
        for flag in flags:
            evidence = self.flags.get(flag)
            if evidence is not None:
                found.extend(evidence.spans)
        return sorted(found, key=lambda s: (s.start, s.end))

    def is_weak(self, flag: ProfileFlag) -> bool:
        evidence = self.flags.get(flag)
        return evidence is not None and evidence.weak

    def active(self) -> list[ProfileFlag]:
        return [flag for flag in ProfileFlag if flag in self.flags]
