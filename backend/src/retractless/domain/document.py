"""Document model (spec 6.1): the parsed draft disclosure with character offsets and styles."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class Frozen(BaseModel):
    """Base for all domain models: immutable and strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


BlockKind = Literal["heading", "paragraph", "table", "list_item", "caption", "footnote"]
SourceFormat = Literal["text", "docx", "pdf", "pptx", "html"]


class Span(Frozen):
    """Half-open character range ``[start, end)`` into ``Document.text``."""

    start: int
    end: int

    @model_validator(mode="after")
    def _ordered(self) -> Span:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid span [{self.start}, {self.end})")
        return self

    def overlaps(self, other: Span) -> bool:
        return self.start < other.end and other.start < self.end

    def contains(self, other: Span) -> bool:
        return self.start <= other.start and other.end <= self.end


class Style(Frozen):
    """Visual style of a block. Every field may be unknown (None), e.g. for pasted text."""

    font_name: str | None = None
    font_size: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    color: str | None = None
    heading_level: int | None = None  # 0 = body, 1..6 = heading
    page: int | None = None


class Block(Frozen):
    id: str
    kind: BlockKind
    text: str
    start: int
    end: int
    style: Style | None = None
    table: list[list[str]] | None = None

    @property
    def span(self) -> Span:
        return Span(start=self.start, end=self.end)


class Document(Frozen):
    """Full normalized text plus ordered, non-overlapping blocks.

    Invariant (M1 round-trip criterion): ``block.text == text[block.start:block.end]``.
    """

    text: str
    blocks: list[Block]
    source_format: SourceFormat
    has_style_info: bool

    @model_validator(mode="after")
    def _blocks_match_text(self) -> Document:
        previous_end = 0
        for block in self.blocks:
            if self.text[block.start : block.end] != block.text:
                raise ValueError(f"block {block.id} text does not match its offsets")
            if block.start < previous_end:
                raise ValueError(f"block {block.id} overlaps the previous block")
            previous_end = block.end
        return self

    def block_at(self, offset: int) -> Block | None:
        """Return the block containing ``offset`` (or None if it falls between blocks)."""
        for block in self.blocks:
            if block.start <= offset < block.end:
                return block
        return None

    def block_index(self, block_id: str) -> int:
        for index, block in enumerate(self.blocks):
            if block.id == block_id:
                return index
        raise KeyError(block_id)

    def quote(self, span: Span) -> str:
        return self.text[span.start : span.end]
