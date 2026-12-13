"""Detector ``resource_figure``: resource/reserve figures by category, in sentences and tables.

Example: ``Indicated Mineral Resource of 2.1 Mt at 5.4 g/t Au for 365,000 oz``. Categories:
Measured/Indicated/Inferred, Proven/Proved/Probable, "M&I", "MI&I" and combined forms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from retractless.application.engine.detectors.common import (
    CONTAINED_UNITS,
    ELEMENT,
    GRADE,
    GRADE_UNIT,
    NUM,
    SP,
    TONNAGE,
    blank_abbreviations,
    block_sentences,
    element_symbol,
    grade_unit,
    to_float,
    tonnes_value,
)
from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import ResourceFigure, ResourceKind

_CATEGORY_ALTERNATIVES: list[tuple[str, str]] = [
    ("mii", r"measured\s*,?\s*indicated\s*,?\s*(?:and|&|\+|plus)\s*inferred"),
    ("mii", r"(?-i:M\s?&\s?I\s?&\s?I|MI\s?&\s?I|M\s?\+\s?I\s?\+\s?I|MII)(?![\w&+])"),
    ("measured_indicated", r"measured\s*(?:and|&|\+|plus)\s*indicated"),
    ("measured_indicated", r"(?-i:M\s?&\s?I|M\s?\+\s?I)(?![\w&+])"),
    ("indicated_inferred", r"indicated\s*(?:and|&|\+|plus)\s*inferred"),
    ("measured_inferred", r"measured\s*(?:and|&|\+|plus)\s*inferred"),
    ("proven_probable", r"prov(?:en|ed)\s*(?:and|&|\+|plus)\s*probable|(?-i:P\s?&\s?P|2P)(?!\w)"),
    ("measured", r"measured"),
    ("indicated", r"indicated"),
    ("inferred", r"inferred"),
    ("proven", r"prov(?:en|ed)"),
    ("probable", r"probable"),
]
CATEGORY = re.compile(
    "|".join(f"(?P<c{i}>\\b(?:{p}))" for i, (_, p) in enumerate(_CATEGORY_ALTERNATIVES)),
    re.IGNORECASE,
)
COMBINES_INFERRED = {"mii", "indicated_inferred", "measured_inferred"}
RESERVE_CATEGORIES = {"proven", "probable", "proven_probable"}
_KIND_AFTER = re.compile(r"^\s*(?:mineral\s+|ore\s+)?(?P<kind>resources?|reserves?)", re.IGNORECASE)
_TONNAGE = re.compile(TONNAGE)
_GRADE = re.compile(GRADE)
# Element named before the grade: "an average gold grade of 2.37 grams per tonne".
_GRADE_WORD_FIRST = re.compile(
    rf"(?P<element>{ELEMENT}){SP}+grade{SP}+of{SP}+(?P<value>{NUM}){SP}?(?P<unit>{GRADE_UNIT})"
)
# Grade with the element named elsewhere: "(167.3 M tonnes at 0.68 g/t)".
_GRADE_BARE = re.compile(
    rf"(?P<value>{NUM}){SP}?(?P<unit>{GRADE_UNIT})(?=\s*[)\],;]|\s*$|\s+and\b)"
)
_CONTAINED = re.compile(
    rf"(?P<c>{NUM}){SP}?(?P<cu>(?i:million{SP}+ounces|million{SP}+oz|million{SP}+pounds|"
    rf"billion{SP}+lbs|million{SP}+lbs|"
    rf"thousand{SP}+ounces|thousand{SP}+oz|billion{SP}+pounds|ounces|pounds|lbs?|tonnes)|"
    rf"M{SP}+oz|M{SP}+ounces|K{SP}+oz|Moz|koz|Koz|oz|Mlbs?|Blb|kt|t)(?![A-Za-z/])"
    # "2.61 billion pounds (Blb) of copper equivalent", "35.6 million pounds (Mlb) of cobalt"
    rf"(?:{SP}*\([A-Za-z$]{{1,8}}\))?"
    rf"(?:{SP}+(?:of{SP}+)?(?:contained{SP}+)?(?P<cel>{ELEMENT}))?"
)
_TONNE_PREFIX = re.compile(rf"{TONNAGE}{SP}+(?:(?:of|in){SP}+(?:the{SP}+)?)?$")
# "609 Mt in the Measured and Indicated categories ... and 504 Mt in the Inferred category": the
# tonnage at the end of one segment belongs to the next category.
_NEXT_PREFIX = re.compile(rf"^{SP}+(?:(?:of|in){SP}+(?:the{SP}+)?)?$")


def category_of(match: re.Match[str]) -> str:
    for index, (name, _) in enumerate(_CATEGORY_ALTERNATIVES):
        if match.group(f"c{index}") is not None:
            return name
    raise ValueError("no category group matched")


def is_category_use(text: str, match: re.Match[str]) -> bool:
    """A category word counts if capitalized, abbreviated, or followed by resource/reserve."""
    word = match.group(0)
    return word[0].isupper() or bool(_KIND_AFTER.match(text[match.end() :]))


def _kind(category: str, segment: str) -> ResourceKind:
    if category in RESERVE_CATEGORIES:
        return "reserve"
    if category != "total":
        return "resource"  # measured / indicated / inferred (and combinations) are resources
    lowered = segment.lower()
    if "reserve" in lowered:
        return "reserve"
    return "resource" if "resource" in lowered else "unknown"


@dataclass(frozen=True)
class _Contained:
    value: float
    unit: str
    text: str
    end: int
    element: str | None


def _contained(segment: str, grade: re.Match[str] | None, element: str | None) -> _Contained | None:
    """The contained-metal figure that belongs to this grade: the nearest one on either side,
    for the same element ("2.80 M oz at 0.67 g/t Au" or "2.1 Mt at 5.4 g/t Au for 365,000 oz")."""
    candidates: list[tuple[int, _Contained]] = []
    for match in _CONTAINED.finditer(segment):
        if _NEXT_OF.match(segment[match.end() :]):
            continue  # "... and 202,810 ounces of [Inferred ...]"
        unit_key = re.sub(rf"{SP}+", " ", match.group("cu").lower())
        base, factor = CONTAINED_UNITS.get(unit_key, ("", 1.0))
        after_grade = grade is None or match.start() >= grade.end()
        if not base or (base == "t" and (not match.group("cel") or not after_grade)):
            continue  # a bare tonnage is not contained metal
        found_element = element_symbol(match.group("cel")) if match.group("cel") else None
        if element and found_element and found_element != element:
            continue  # silver ounces next to a gold grade
        if grade is None:
            distance = match.start()
        elif after_grade:
            distance = match.start() - grade.end()
        else:
            distance = grade.start() - match.end()
        value = to_float(match.group("c")) * factor
        candidates.append(
            (distance, _Contained(value, base, match.group(0), match.end(), found_element))
        )
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


_NEXT_OF = re.compile(rf"^{SP}+(?:of{SP}+)?(?:the{SP}+)?$")
_CONTAINED_PREFIX = re.compile(
    rf"(?P<c>{NUM}){SP}?(?P<cu>(?i:million{SP}+ounces|million{SP}+oz|thousand{SP}+ounces|ounces|oz|"
    rf"Moz|koz|million{SP}+pounds|billion{SP}+pounds|Mlbs?|Blb|lbs?|pounds))"
    rf"(?:{SP}+of{SP}+(?:contained{SP}+)?(?P<pel>{ELEMENT}))?{SP}+(?:of{SP}+)?(?:the{SP}+)?$"
)
# "containing 2,189 tonnes of scandium" is contained metal, not the tonnage of the resource.
_CONTAINED_BEFORE = re.compile(
    r"contain(?:s|ing|ed)?\s+(?:approximately\s+|about\s+|some\s+)?$", re.I
)
_CONTAINED_AFTER = re.compile(rf"^{SP}+of{SP}+(?:contained{SP}+)?{ELEMENT}")


def _ore_tonnage(segment: str) -> re.Match[str] | None:
    for match in _TONNAGE.finditer(segment):
        before = segment[max(0, match.start() - 30) : match.start()]
        after = segment[match.end() :]
        if _CONTAINED_BEFORE.search(before) or _CONTAINED_AFTER.match(after):
            continue
        if _NEXT_PREFIX.match(after):
            continue
        return match
    return None


_CUTOFF_AFTER = re.compile(r"^\s*(?:\(\w+\)\s*)?(?:cut-?\s?off|cutoff)", re.IGNORECASE)
_CUTOFF_BEFORE = re.compile(r"(?:cut-?\s?off|cutoff)(?:\s+grades?)?(?:\s+of)?\s*$", re.IGNORECASE)


_METAL_RESOURCES = re.compile(
    rf"(?P<el>{ELEMENT}){SP}+(?:mineral{SP}+)?(?:resources?|reserves?)\b", re.IGNORECASE
)
_LEAD_END = re.compile(rf"\bof{SP}+(?:the{SP}+)?$")


def _lead_style(text: str) -> bool:
    """Tonnage plus grade or contained metal, ending in 'of': the figure belongs to the
    category that follows."""
    if not _LEAD_END.search(text) or _ore_tonnage(text) is None:
        return False
    return _grade(text) is not None or bool(_CONTAINED.search(text))


def _grade(segment: str) -> re.Match[str] | None:
    """The estimate's grade, skipping cut-offs ("at a 0.2% copper equivalent (CuEq) cut-off")."""
    for pattern in (_GRADE, _GRADE_WORD_FIRST, _GRADE_BARE):
        for match in pattern.finditer(segment):
            before = segment[max(0, match.start() - 25) : match.start()]
            if _CUTOFF_AFTER.match(segment[match.end() :]) or _CUTOFF_BEFORE.search(before):
                continue
            return match
    return None


def _segment_figure(
    document: Document,
    block: Block,
    start: int,
    end: int,
    category: str,
    label: str,
    *,
    lead: bool = False,
) -> ResourceFigure | None:
    """``lead``: the figures precede the category ("16.8 Mt at 3.02 g/t Au for 1.63 Moz of
    Measured & Indicated Mineral Resources"); the segment then ends with the label."""
    text = blank_abbreviations(block.text)
    segment = text[start:end]
    tonnes = _ore_tonnage(segment)
    prefix = None if lead else _TONNE_PREFIX.search(text[max(0, start - 40) : start])
    grade = _grade(segment)
    element = (
        element_symbol(grade.group("element"))
        if grade and "element" in grade.groupdict() and grade.group("element")
        else None
    )
    if element is None and (named := _METAL_RESOURCES.search(segment)):
        element = element_symbol(named.group("el"))  # "gold resources at 4.98 g/t"
    contained = _contained(segment, grade, element)
    # Where the quote starts, relative to the segment: earlier when a figure precedes the label.
    first = 0
    if prefix is not None:
        first = prefix.start() - len(text[max(0, start - 40) : start])
    if contained is None and not lead:
        # "601,158 ounces of Measured and Indicated gold resources at 4.98 g/t"
        before = text[max(0, start - 40) : start]
        if found := _CONTAINED_PREFIX.search(before):
            unit_key = re.sub(rf"{SP}+", " ", found.group("cu").lower())
            base, factor = CONTAINED_UNITS.get(unit_key, ("", 1.0))
            if base:
                pel = element_symbol(found.group("pel")) if found.group("pel") else None
                if element is None or pel is None or pel == element:
                    element = element or pel
                    contained = _Contained(
                        to_float(found.group("c")) * factor, base, found.group(0).strip(), 0, pel
                    )
                    first = min(first, found.start() - len(before))
    if not (tonnes or prefix or grade or contained):
        return None
    ends = (
        [len(segment) if lead else len(label)]
        + [m.end() for m in (tonnes, grade) if m]
        + ([contained.end] if contained and contained.end else [])
    )
    if lead and tonnes:
        first = tonnes.start()  # lead style: quote from the tonnage
    span = Span(start=block.start + start + first, end=block.start + start + max(ends))
    tonne_match = tonnes or prefix
    return ResourceFigure(
        span=span,
        text=document.text[span.start : span.end],
        category=category,
        category_text=label,
        kind=_kind(category, segment),
        tonnes=_tonnes(tonne_match),
        tonnes_text=tonne_match.group(0) if tonne_match else None,
        grade=to_float(grade.group("value")) if grade else None,
        grade_text=grade.group("value") if grade else None,
        grade_unit=grade_unit(grade.group("unit")) if grade else None,
        element=element or (contained.element if contained else None),
        contained=contained.value if contained else None,
        contained_unit=contained.unit if contained else None,
        contained_text=contained.text if contained else None,
        block_id=block.id,
    )


def _tonnes(match: re.Match[str] | None) -> float | None:
    return tonnes_value(match.group("tonnes"), match.group("tunit")) if match else None


def _text_figures(document: Document, block: Block) -> list[ResourceFigure]:
    figures: list[ResourceFigure] = []
    for sentence in block_sentences(block):
        rel_start, rel_end = sentence.start - block.start, sentence.end - block.start
        matches = [
            m
            for m in CATEGORY.finditer(block.text, rel_start, rel_end)
            if is_category_use(block.text, m)
        ]
        text = blank_abbreviations(block.text)
        for index, match in enumerate(matches):
            lead_start = matches[index - 1].end() if index else rel_start
            if _lead_style(text[lead_start : match.start()]):
                figure = _segment_figure(
                    document,
                    block,
                    lead_start,
                    match.end(),
                    category_of(match),
                    match.group(0),
                    lead=True,
                )
                if figure is not None:
                    figures.append(figure)
                continue
            end = matches[index + 1].start() if index + 1 < len(matches) else rel_end
            figure = _segment_figure(
                document, block, match.start(), end, category_of(match), match.group(0)
            )
            if figure is not None:
                figures.append(figure)
    return figures


def detect(document: Document) -> list[ResourceFigure]:
    """Figures written in sentences. Tables are parsed by ``resource_table``."""
    figures: list[ResourceFigure] = []
    for block in document.blocks:
        if not (block.kind == "table" and block.table):
            figures.extend(_text_figures(document, block))
    return figures
