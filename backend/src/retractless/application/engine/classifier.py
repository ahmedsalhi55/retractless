"""Builds the ``ContentProfile`` (spec 10) from detector facts. Deterministic signals only.

The optional LLM step (M5) may confirm or reject a flag with a verified quote, never add one.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from retractless.application.engine.detectors.common import CONTAINED_UNITS, NUM, TONNAGE
from retractless.application.engine.sentences import sentence_containing, sentence_spans
from retractless.application.questions import CheckContext
from retractless.domain.document import Document, Span
from retractless.domain.facts import Fact, Facts, GradeInterval
from retractless.domain.profile import ContentProfile, FlagEvidence, ProfileFlag, Regime

F = ProfileFlag
_NOT_ASSAY = re.compile(
    r"(?:cut-?\s?off|head|feed|diluted|average|reserve|resource|mill|recovered|price|mined|"
    r"milled|processed|LOM|life[- ]of[- ]mine)\s+(?:grade\s+)?(?:of\s+|is\s+|at\s+|=\s*)?$",
    re.IGNORECASE,
)
# Thresholds in lab and reporting notes, with or without a width: "samples returning >10 g/t",
# "intercepts greater than 1.00 g/t Au over 1.0 m".
_THRESHOLD = re.compile(
    r"(?:>|≥|>=|greater\s+than|above|exceeding|in\s+excess\s+of|over-?limit)\s*$", re.IGNORECASE
)
# "Internal estimates indicate ... the material contains an average of 9.41% MgO, 2.3% K2O":
# an estimate of average content, not a sample result.
_AVERAGE_CONTENT = re.compile(
    r"(?:internal|management)\s+estimates?|contains?\s+an\s+average|estimated\s+average",
    re.IGNORECASE,
)
_SAMPLE_WORDS = re.compile(
    r"\bhole|\bdrill|intersect|intercept|\bcore\b|\bsamples?\b|\bassay|\bchannel|\btrench",
    re.IGNORECASE,
)
# "cut-off grades 1.92 g/t and 1.43 g/t Au", "at a 0.2% CuEq Cut-Off": thresholds, not results.
_CUTOFF_BEFORE = re.compile(
    r"(?:cut-?\s?off|cutoff)\s+grades?\b(?:[^.;:]|\.(?=\d)){0,40}$", re.IGNORECASE
)
_CUTOFF_SENTENCE = re.compile(r"\b(?:cut-?\s?off|cutoff)\s+grades?\b", re.IGNORECASE)
_CUTOFF_AFTER = re.compile(r"^\s*(?:\w+\s*)?(?:cut-?\s?off|cutoff)\b", re.IGNORECASE)
_DRILL_WORDS = re.compile(r"\bhole|\bdrill|intersect|intercept|\bcore\b", re.IGNORECASE)
_HIGHLIGHTS = re.compile(r"^\s*(?:highlights|key\s+points|summary)\s*:?\s*$", re.IGNORECASE)
FOREIGN_CODES = {
    Regime.CA: {"JORC", "SAMREC", "S-K 1300", "PERC"},
    Regime.AU: {"NI 43-101", "SAMREC", "S-K 1300", "PERC", "CIM", "foreign_estimate"},
}
STRONG_ECONOMIC = {"npv", "irr", "payback", "cash_flow", "ebitda", "aisc"}
FINANCIAL = {"npv", "irr", "cash_flow", "revenue", "ebitda", "payback"}


# Phrase categories that are about legal text itself and stay inside boilerplate zones.
_ZONE_CATEGORIES = {
    "boilerplate",
    "forward_looking",
    "streamlined_cp",
    "technical_report_filed",
    "cp_consent",
    "table1",
}
_ZONED_FIELDS = (
    "grade_intervals",
    "metal_equivalents",
    "resource_figures",
    "money_figures",
    "economic_terms",
    "study_mentions",
    "code_mentions",
    "exploration_targets",
    "lab_mentions",
)


def content_facts(facts: Facts) -> Facts:
    """Facts outside standard legal text: 'cash flow' in a forward-looking-statement list or
    'production targets' in an LR 5.19.2 confirmation is not disclosure."""
    zones = [p.span for p in facts.phrases_in("boilerplate")]
    if not zones:
        return facts

    def keep(span: Span) -> bool:
        return not any(zone.contains(span) for zone in zones)

    update: dict[str, object] = {
        name: tuple(f for f in getattr(facts, name) if keep(f.span)) for name in _ZONED_FIELDS
    }
    update["phrases"] = tuple(
        p for p in facts.phrases if p.category in _ZONE_CATEGORIES or keep(p.span)
    )
    return facts.model_copy(update=update)


# A tonnage or a contained-metal quantity: what makes a historical estimate an estimate.
_FIGURE = re.compile(
    rf"{TONNAGE}|{NUM}\s?(?:"
    + "|".join(re.escape(u) for u in CONTAINED_UNITS if u not in ("t", "mt", "kt"))
    + r")\b",
    re.IGNORECASE,
)


def _with_figures(document: Document, spans: Iterable[Span]) -> bool:
    """A historical estimate is disclosed when a tonnage or contained metal is given in the same
    or the next sentence, or in a table right after; 'larger than historical estimates' alone
    discloses nothing."""
    for span in spans:
        block = document.block_at(span.start)
        if block is None:
            continue
        sentences = sentence_spans(block.text, block.start)
        index = next((i for i, s in enumerate(sentences) if s.contains(span)), None)
        nearby = (
            [document.quote(s) for s in sentences[index : index + 2]]
            if index is not None
            else [block.text]
        )
        following = document.block_index(block.id) + 1
        if following < len(document.blocks) and document.blocks[following].kind == "table":
            nearby.append(document.blocks[following].text)
        if any(_FIGURE.search(text) for text in nearby):
            return True
    return False


def _spans(facts: Iterable[Fact]) -> tuple[Span, ...]:
    return tuple(sorted({fact.span for fact in facts}, key=lambda s: (s.start, s.end)))


def assay_intervals(document: Document, facts: Facts) -> list[GradeInterval]:
    """Grades that are sample results (not resource grades, target ranges or cut-offs)."""
    excluded = [f.span for f in (*facts.resource_figures, *facts.exploration_targets)]
    # "426Mt grading 561ppm Li2O and 0.95% B2O3": the second grade belongs to the estimate too.
    estimate_sentences = [
        _sentence_span(document, f.span) for f in facts.resource_figures if f.source == "text"
    ]
    # Grades typed inside a resource table (e.g. its cut-off column) are not sample results.
    resource_tables = [
        block.span
        for block in document.blocks
        if block.kind == "table" and any(f.block_id == block.id for f in facts.resource_figures)
    ]
    result = []
    for interval in facts.grade_intervals:
        if any(interval.span.overlaps(span) for span in excluded):
            continue
        if interval.source == "text" and any(
            s.contains(interval.span) for s in (*estimate_sentences, *resource_tables)
        ):
            continue
        if interval.source == "text" and _not_assay(document, interval):
            continue
        result.append(interval)
    return result


def _not_assay(document: Document, interval: GradeInterval) -> bool:
    """A grade that is a cut-off, mined or resource grade. A grade with a width is a result."""
    before = document.text[max(0, interval.span.start - 60) : interval.span.start]
    after = document.text[interval.span.end : interval.span.end + 20]
    if _CUTOFF_BEFORE.search(before) or _CUTOFF_AFTER.search(after) or _THRESHOLD.search(before):
        return True
    if interval.width is not None:
        return False
    sentence = _sentence(document, interval.span)
    if _AVERAGE_CONTENT.search(sentence) and not _SAMPLE_WORDS.search(sentence):
        return True
    # "cut-off grade of 1.92 g/t Au for economic mineralisation ... and 1.43 g/t Au for marginal"
    if interval.hole_id is None and _CUTOFF_SENTENCE.search(sentence):
        return True
    return bool(_NOT_ASSAY.search(before[-40:]))


def _drilling(document: Document, facts: Facts, assays: list[GradeInterval]) -> tuple[Span, ...]:
    found = [
        i
        for i in assays
        if i.source == "table"
        or (i.width is not None and (i.hole_id or _DRILL_WORDS.search(_sentence(document, i.span))))
    ]
    tables = [t for t in facts.drill_tables if {"from", "to", "width", "grade"} & set(t.columns)]
    return _spans([*found, *tables])


def _sentence(document: Document, span: Span) -> str:
    block = document.block_at(span.start)
    if block is None:
        return ""
    sentence = sentence_containing(sentence_spans(block.text, block.start), span.start)
    return document.quote(sentence) if sentence else block.text


def _sentence_span(document: Document, span: Span) -> Span:
    block = document.block_at(span.start)
    if block is None:
        return span
    return sentence_containing(sentence_spans(block.text, block.start), span.start) or block.span


def _same_block(document: Document, a: Span, b: Span) -> bool:
    block_a, block_b = document.block_at(a.start), document.block_at(b.start)
    return block_a is not None and block_a == block_b


FOREIGN_CODE_REACH = 3  # paragraphs between the code name and the estimate figures


def _near(document: Document, a: Span, b: Span, reach: int) -> bool:
    block_a, block_b = document.block_at(a.start), document.block_at(b.start)
    if block_a is None or block_b is None:
        return False
    return abs(document.block_index(block_a.id) - document.block_index(block_b.id)) <= reach


def _foreign(document: Document, facts: Facts, regime: Regime) -> tuple[Span, ...]:
    """Foreign-code names (JORC, SAMREC, ...) near resource figures. Releases often give the
    figures in a table and name the code in the note under it."""
    codes = [c for c in facts.code_mentions if c.code in FOREIGN_CODES[regime]]
    near = [
        c
        for c in codes
        if c.code == "foreign_estimate"
        or any(_near(document, c.span, r.span, FOREIGN_CODE_REACH) for r in facts.resource_figures)
    ]
    return _spans(near)


def _economic(document: Document, facts: Facts) -> tuple[Span, ...]:
    strong = [t for t in facts.economic_terms if t.term in STRONG_ECONOMIC]
    with_money = [
        t
        for t in facts.economic_terms
        if any(
            m.context_kind == "economic" and _same_block(document, t.span, m.span)
            for m in facts.money_figures
        )
    ]
    return _spans([*strong, *with_money])


def _forecast(document: Document, facts: Facts) -> tuple[Span, ...]:
    return _spans(
        [
            t
            for t in facts.economic_terms
            if t.term in FINANCIAL
            and any(_same_block(document, t.span, m.span) for m in facts.money_figures)
        ]
    )


def _headline(document: Document) -> tuple[Span, ...]:
    if not document.blocks:
        return ()
    first = document.blocks[0]
    spans = []
    looks_like_title = len(first.text) <= 200 and not first.text.rstrip().endswith((".", ":"))
    if first.kind == "heading" or looks_like_title:
        spans.append(first.span)
    spans += [b.span for b in document.blocks if _HIGHLIGHTS.match(b.text)]
    return tuple(spans)


def _phrases(facts: Facts, *categories: str, terms: set[str] | None = None) -> tuple[Span, ...]:
    return _spans(p for p in facts.phrases_in(*categories) if terms is None or p.term in terms)


def _streamlined(facts: Facts) -> tuple[Span, ...]:
    strong = _phrases(facts, "streamlined_cp", terms={"not_aware"})
    if strong:
        return strong
    original = _phrases(facts, "streamlined_cp", terms={"original_announcement"})
    return original if original and facts.qp_mentions else ()


_RATE_WORDS = re.compile(
    r"\bper\s+(?:year|annum|day|month)|\bannual(?:ly)?\b|\bpa\b|/\s?y(?:ea)?r", re.IGNORECASE
)


def standalone_metal_quantities(document: Document, facts: Facts) -> tuple[Span, ...]:
    """Stand-alone metal quantities ('3kg of gold') - not those inside resource figures,
    exploration targets or production rates."""
    excluded = [
        f.span
        for f in (
            *facts.resource_figures,
            *facts.exploration_targets,
            *facts.phrases_in("production_target"),
        )
    ]
    figure_sentences = [_sentence_span(document, f.span) for f in facts.resource_figures]
    return _spans(
        p
        for p in facts.phrases_in("metal_quantity")
        if not any(p.span.overlaps(span) for span in excluded)
        # "...for 186 Moz of silver and 1.6 Moz of gold": the second metal belongs to the figure
        and not any(sentence.contains(p.span) for sentence in figure_sentences)
        and not _RATE_WORDS.search(_sentence(document, p.span))
    )


def _studies(facts: Facts, *kinds: str) -> tuple[Span, ...]:
    return _spans(s for s in facts.study_mentions if s.study in kinds)


_STUDY_FLAGS = (F.PEA, F.SCOPING_STUDY, F.PFS_FS_TERMS)
_RESULT_FLAGS = (F.ECONOMIC_ANALYSIS, F.PRODUCTION_TARGET, F.FORECAST_FINANCIALS)


def _signals(
    document: Document, facts: Facts
) -> tuple[dict[ProfileFlag, tuple[Span, ...]], set[ProfileFlag]]:
    """Flag evidence, plus the flags set only by passing mentions (weak)."""
    facts = content_facts(facts)
    assays = assay_intervals(document, facts)
    found: dict[ProfileFlag, tuple[Span, ...]] = {
        F.ASSAY_RESULTS: _spans(assays),
        F.DRILLING_RESULTS: _drilling(document, facts, assays),
        F.VISUAL_ESTIMATE: _phrases(facts, "visual_estimate"),
        F.RESOURCES: _spans(r for r in facts.resource_figures if r.kind != "reserve"),
        F.RESERVES: _spans(r for r in facts.resource_figures if r.kind == "reserve"),
        F.PEA: _studies(facts, "pea"),
        F.SCOPING_STUDY: _studies(facts, "scoping"),
        F.PFS_FS_TERMS: _studies(facts, "pfs", "fs"),
        F.PRODUCTION_DECISION: _studies(facts, "production_decision"),
        # A target needs figures: "exploration targets" alone usually means places to drill.
        F.EXPLORATION_TARGET: _merge(
            _spans(facts.exploration_targets),
            _phrases(facts, "exploration_target", terms={"target_range"}),
        ),
        F.HISTORICAL_ESTIMATE: _spans(
            c for c in facts.code_mentions if c.code in {"historical", "non_compliant"}
        ),
        F.METAL_EQUIVALENT: _spans(e for e in facts.metal_equivalents if not e.is_cutoff),
        F.ECONOMIC_ANALYSIS: _economic(document, facts),
        F.FORECAST_FINANCIALS: _forecast(document, facts),
        F.PRODUCTION_TARGET: _phrases(facts, "production_target"),
        F.ADJACENT_PROPERTY: _phrases(facts, "adjacent_property"),
        F.PEER_COMPARISON: _phrases(facts, "peer_comparison"),
        F.FORWARD_LOOKING: _phrases(facts, "forward_looking"),
        F.TECHNICAL_REPORT_FILED: _phrases(facts, "technical_report_filed"),
        F.STREAMLINED_CP_STATEMENT: _streamlined(facts),
        F.HEADLINE_PRESENT: _headline(document),
    }
    activity = _merge(
        _phrases(facts, "exploration_activity"), standalone_metal_quantities(document, facts)
    )
    found[F.EXPLORATION_INFO] = _merge(
        found[F.ASSAY_RESULTS], found[F.DRILLING_RESULTS], found[F.VISUAL_ESTIMATE], activity
    )
    technical_flags = (
        F.EXPLORATION_INFO,
        F.RESOURCES,
        F.RESERVES,
        F.METAL_EQUIVALENT,
        F.EXPLORATION_TARGET,
        F.PEA,
        F.SCOPING_STUDY,
        F.PFS_FS_TERMS,
        F.HISTORICAL_ESTIMATE,
        F.ECONOMIC_ANALYSIS,
        F.PRODUCTION_TARGET,
    )
    weak: set[ProfileFlag] = set()
    if found[F.HISTORICAL_ESTIMATE] and not _with_figures(document, found[F.HISTORICAL_ESTIMATE]):
        weak.add(F.HISTORICAL_ESTIMATE)
    if not any(found[f] for f in _RESULT_FLAGS):
        weak |= {f for f in _STUDY_FLAGS if found[f]}  # a study named, no results given
    found[F.SCIENTIFIC_TECHNICAL] = _merge(
        *(found[f] for f in technical_flags), _spans(facts.lab_mentions)
    )
    strong = [f for f in technical_flags if found[f] and f not in weak]
    if found[F.SCIENTIFIC_TECHNICAL] and not strong:
        weak.add(F.SCIENTIFIC_TECHNICAL)  # only lab names, study names or bare mentions
    return found, weak


def _merge(*groups: tuple[Span, ...]) -> tuple[Span, ...]:
    return tuple(
        sorted({span for group in groups for span in group}, key=lambda s: (s.start, s.end))
    )


def classify(
    document: Document,
    facts: Facts,
    context: CheckContext,
    confirm: Callable[[ProfileFlag, FlagEvidence], bool] | None = None,
) -> ContentProfile:
    """Set each flag that has evidence. ``confirm`` (LLM, M5) may only reject a flag."""
    signals, weak = _signals(document, facts)
    flags: dict[ProfileFlag, FlagEvidence] = {
        flag: FlagEvidence(spans=spans, weak=flag in weak)
        for flag, spans in signals.items()
        if spans
    }
    content = content_facts(facts)
    foreign = {regime: _foreign(document, content, regime) for regime in context.regimes}
    regimes = frozenset(r for r, spans in foreign.items() if spans)
    if regimes:
        flags[F.FOREIGN_CODE_ESTIMATE] = FlagEvidence(
            spans=_merge(*foreign.values()), regimes=regimes
        )
    if confirm is not None:
        flags = {flag: ev for flag, ev in flags.items() if confirm(flag, ev)}
    return ContentProfile(flags=flags)
