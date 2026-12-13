"""Deterministic detectors (spec 9). ``run_detectors`` produces all ``Facts`` for a document."""

from __future__ import annotations

from retractless.application.engine.detectors import (
    adjacent_property,
    boilerplate,
    code_mentions,
    dates,
    disclosure_phrases,
    drill_table,
    economic_terms,
    exploration_target,
    forward_looking,
    grade_interval,
    lab_mention,
    metal_equivalent,
    metal_quantity,
    money_figure,
    peer_comparison,
    promotional_terms,
    qp_cp_mention,
    resource_figure,
    resource_table,
    study_mentions,
    units,
    visual_estimate,
)
from retractless.domain.document import Document
from retractless.domain.facts import Facts


def run_detectors(document: Document) -> Facts:
    tables, table_intervals = drill_table.detect(document)
    intervals = sorted(
        grade_interval.detect(document) + table_intervals, key=lambda f: f.span.start
    )
    resources = sorted(
        resource_figure.detect(document) + resource_table.detect(document),
        key=lambda f: f.span.start,
    )
    phrase_facts = (
        exploration_target.detect_phrases(document)
        + visual_estimate.detect(document)
        + forward_looking.detect(document)
        + adjacent_property.detect(document)
        + peer_comparison.detect(document)
        + promotional_terms.detect(document)
        + disclosure_phrases.detect(document)
        + metal_quantity.detect(document)
        + boilerplate.detect(document)
    )
    return Facts(
        grade_intervals=tuple(intervals),
        metal_equivalents=tuple(metal_equivalent.detect(document)),
        resource_figures=tuple(resources),
        qp_mentions=tuple(qp_cp_mention.detect(document)),
        lab_mentions=tuple(lab_mention.detect(document)),
        money_figures=tuple(money_figure.detect(document)),
        economic_terms=tuple(economic_terms.detect(document)),
        study_mentions=tuple(study_mentions.detect(document)),
        code_mentions=tuple(code_mentions.detect(document)),
        date_mentions=tuple(dates.detect(document)),
        drill_tables=tuple(tables),
        phrases=tuple(sorted(phrase_facts, key=lambda f: f.span.start)),
        exploration_targets=tuple(exploration_target.detect(document)),
        units=tuple(units.detect(document)),
    )


__all__ = ["run_detectors"]
