"""M0: domain models are frozen and enforce their invariants."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from retractless.domain.document import Block, Document, Span
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, FlagEvidence, ProfileFlag, Regime


def _doc(text: str, blocks: list[Block]) -> Document:
    return Document(text=text, blocks=blocks, source_format="text", has_style_info=False)


def test_span_rejects_negative_or_reversed() -> None:
    with pytest.raises(ValidationError):
        Span(start=5, end=2)
    with pytest.raises(ValidationError):
        Span(start=-1, end=2)


def test_span_overlap_and_contains() -> None:
    a, b = Span(start=0, end=10), Span(start=5, end=15)
    assert a.overlaps(b)
    assert not a.contains(b)
    assert a.contains(Span(start=2, end=3))


def test_models_are_frozen() -> None:
    span = Span(start=0, end=1)
    with pytest.raises(ValidationError):
        setattr(span, "start", 3)  # noqa: B010 - testing immutability


def test_document_requires_block_text_to_match_offsets() -> None:
    text = "Title\n\nBody text."
    ok = _doc(text, [Block(id="b0", kind="heading", text="Title", start=0, end=5)])
    assert ok.block_at(2) is not None
    with pytest.raises(ValidationError):
        _doc(text, [Block(id="b0", kind="heading", text="Wrong", start=0, end=5)])


def test_document_rejects_overlapping_blocks() -> None:
    text = "abcdef"
    with pytest.raises(ValidationError):
        _doc(
            text,
            [
                Block(id="b0", kind="paragraph", text="abcd", start=0, end=4),
                Block(id="b1", kind="paragraph", text="cdef", start=2, end=6),
            ],
        )


def test_profile_flag_regimes() -> None:
    span = Span(start=0, end=4)
    profile = ContentProfile(
        flags={
            ProfileFlag.RESOURCES: FlagEvidence(spans=(span,)),
            ProfileFlag.FOREIGN_CODE_ESTIMATE: FlagEvidence(
                spans=(span,), regimes=frozenset({Regime.CA})
            ),
        }
    )
    assert profile.has(ProfileFlag.RESOURCES, Regime.AU)
    assert profile.has(ProfileFlag.FOREIGN_CODE_ESTIMATE, Regime.CA)
    assert not profile.has(ProfileFlag.FOREIGN_CODE_ESTIMATE, Regime.AU)
    assert profile.spans(ProfileFlag.RESOURCES) == [span]


def test_finding_defaults() -> None:
    finding = Finding(
        rule_id="CA-QP-01", status=FindingStatus.FAIL, severity="must_fix", message="m"
    )
    assert finding.evidence == []
    assert finding.missing_items == []
