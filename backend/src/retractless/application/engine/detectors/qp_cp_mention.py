"""Detector ``qp_cp_mention``: qualified/competent person statements with name and relationship.

Catches ``qualified person``, ``QP``, ``competent person``, ``P.Geo.``, ``P.Eng.``, ``géo.``,
``ing.``, ``MAusIMM``, ``MAIG``, ``FAusIMM`` plus a nearby person name.
"""

from __future__ import annotations

import re

from retractless.domain.document import Block, Document, Span
from retractless.domain.facts import QPMention

DESIGNATION = (
    r"P\.\s?Geo(?:l)?\.?|P\.\s?Eng\.?|P\.\s?Geol\.?|PGeo|PEng|g[ée]o\.|(?<![A-Za-z])ing\.|"
    r"F?AusIMM(?:\s?\(CP\))?|M\s?AusIMM(?:\s?\(CP\))?|F?MAIG|FAIG|MAIG|RPGeo|Pr\.\s?Sci\.\s?Nat\.?|"
    r"SME-RM|CPG|P\.\s?G\.|Ph\.?D\.?|FGS|MIMMM|CEng"
)
_NAME_TOKEN = r"[A-ZÀ-Ö][a-zà-öø-ÿ'’]+(?:-[A-ZÀ-Ö][a-zà-öø-ÿ'’]+)?"
NAME = rf"(?:(?:Mr|Ms|Mrs|Dr|Prof)\.?\s+)?{_NAME_TOKEN}(?:\s+[A-Z]\.)?(?:\s+{_NAME_TOKEN}){{1,2}}"
NAME_WITH_DESIGNATION = re.compile(rf"(?P<name>{NAME}),?\s+\(?(?P<des>{DESIGNATION})")
NAME_ANY = re.compile(rf"(?P<name>{NAME})")
PHRASE = re.compile(
    r"qualified\s+persons?|competent\s+persons?|\bQPs?\b|\bCPs?\b(?=\s|,|\.)", re.IGNORECASE
)
DESIGNATION_ONLY = re.compile(rf"(?P<des>{DESIGNATION})")
RELATIONSHIP = re.compile(
    r"not\s+independent|independent|full[- ]time\s+employee|employee|employed\s+by|consultant|"
    r"contractor|officer|director|related\s+party|shareholder|vice[- ]president|\bVP\b|"
    r"president|chief\s+\w+|\bCEO\b|\bCOO\b|exploration\s+manager|\bmanager\b|principal\s+"
    r"geologist|senior\s+geologist|of\s+the\s+company",
    re.IGNORECASE,
)
ROLE = re.compile(
    r"reviewed,?\s+(?:verified\s+)?and\s+approved|prepared|supervised|approved|compiled|verified|"
    r"reviewed",
    re.IGNORECASE,
)
ORG = re.compile(
    r"AusIMM|\bAIG\b|Australasian Institute of Mining and Metallurgy|Australian Institute of "
    r"Geoscientists|RPEQ|SACNASP|ECSA|IOM3|\bSME\b|APEGBC|\bEGBC\b|\bAPGO\b|\bPGO\b|\bOGQ\b|"
    r"\bOIQ\b|APEGA|\bPEO\b|Engineers and Geoscientists British Columbia|Professional "
    r"Geoscientists Ontario|Ordre des g[ée]ologues du Qu[ée]bec|Recognised Professional "
    r"Organisation|\bRPO\b|MAusIMM|FAusIMM|MAIG|FAIG"
)
NOT_NAME_WORDS = frozenset(
    [
        "The",
        "This",
        "That",
        "These",
        "Company",
        "Vice",
        "President",
        "Mineral",
        "Minerals",
        "Resource",
        "Resources",
        "Reserve",
        "Reserves",
        "Qualified",
        "Person",
        "Competent",
        "National",
        "Instrument",
        "Exploration",
        "Manager",
        "Chief",
        "Executive",
        "Officer",
        "Director",
        "Senior",
        "Geologist",
        "Technical",
        "Report",
        "Main",
        "North",
        "South",
        "East",
        "West",
        "Zone",
        "Project",
        "Property",
        "Corp",
        "Inc",
        "Ltd",
        "Limited",
        "Gold",
        "Silver",
        "Copper",
        "Mining",
        "Metals",
        "Hole",
        "Drill",
        "Table",
        "Figure",
        "Section",
        "Appendix",
        "Code",
        "Annual",
        "Fellow",
        "Member",
        "Australasian",
        "Institute",
        "Australian",
        "Professional",
        "Engineers",
        "Geoscientists",
        "Ontario",
        "Quebec",
        "Québec",
        "British",
        "Columbia",
        "Western",
        "Australia",
        "Laboratory",
        "Laboratories",
        "Bureau",
        "Veritas",
        "Global",
        "Canada",
        "Results",
        "Highlights",
        "Drilling",
        "Program",
        "Programme",
        "Statement",
        "Information",
        "Scientific",
        "Mr",
        "Ms",
        "Dr",
        "Prof",
        "Principal",
        "Consulting",
        "Services",
        "Group",
        "Association",
        "Order",
        "Ordre",
        "Engineering",
        "Geology",
        "Geological",
        "Survey",
        "Board",
        "Committee",
    ]
)


def plausible_name(name: str) -> bool:
    tokens = [t.strip(".") for t in re.split(r"\s+", name) if t.strip(".")]
    words = [t for t in tokens if len(t) > 1 and t not in {"Mr", "Ms", "Mrs", "Dr", "Prof"}]
    return len(words) >= 2 and not any(w in NOT_NAME_WORDS for w in words)


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(0) if match else None


def _kind(text: str) -> str:
    lowered = text.lower()
    if "competent person" in lowered or re.search(r"AusIMM|\bAIG\b|MAIG|\bCP\b", text):
        return "cp" if "qualified person" not in lowered else "qp"
    return "qp"


def _mentions_in_block(block: Block) -> list[QPMention]:
    text = block.text
    named = [m for m in NAME_WITH_DESIGNATION.finditer(text) if plausible_name(m.group("name"))]
    phrase = PHRASE.search(text)
    if not named and not phrase and not DESIGNATION_ONLY.search(text):
        return []
    if not named and phrase:
        # The name may sit far from the first "Competent Person": "... compiled by Mr Marc
        # Twining BSc (Hons). Mr Twining is an employee ... to qualify as a Competent Person".
        anchors = [m.start() for m in PHRASE.finditer(text)] + [
            m.start() for m in ROLE.finditer(text)
        ]
        named = [
            m
            for m in NAME_ANY.finditer(text)
            if plausible_name(m.group("name")) and any(abs(m.start() - a) < 250 for a in anchors)
        ]
    common = {
        "relationship": _first(RELATIONSHIP, text),
        "role": _first(ROLE, text),
        "professional_org": _first(ORG, text),
        "kind": _kind(text),
        "block_id": block.id,
    }
    if not named:
        anchor = phrase or DESIGNATION_ONLY.search(text)
        assert anchor is not None
        span = Span(start=block.start + anchor.start(), end=block.start + anchor.end())
        des = DESIGNATION_ONLY.search(text)
        return [
            QPMention(
                span=span,
                text=anchor.group(0),
                name=None,
                designation=des.group("des") if des else None,
                **common,
            )
        ]
    return [
        QPMention(
            span=Span(start=block.start + m.start(), end=block.start + m.end()),
            text=m.group(0),
            name=m.group("name"),
            designation=m.groupdict().get("des"),
            **common,
        )
        for m in named
    ]


# "... prepared by the Competent Person whose name appears in the same row" + a table of names.
TABLE_FORM = re.compile(
    r"names?\s+appears?|(?:in|listed\s+in)\s+the\s+(?:following\s+)?table|table\s+below|"
    r"following\s+table",
    re.IGNORECASE,
)
TITLED_NAME = re.compile(
    rf"(?:Mr|Ms|Mrs|Dr|Prof)\.?\s+{_NAME_TOKEN}(?:\s+[A-Z]\.)?(?:\s+{_NAME_TOKEN}){{0,2}}"
)
_TABLE_REACH = 120  # blocks: pasted tables put every cell in its own paragraph
_PARAGRAPH = 400  # a block this long after the table ends it


def _table_form(blocks: list[Block], index: int) -> list[QPMention]:
    statement = blocks[index]
    phrase = PHRASE.search(statement.text)
    if phrase is None:
        return []
    names: list[str] = []
    cells: list[str] = []
    for block in blocks[index + 1 : index + 1 + _TABLE_REACH]:
        if block.kind != "table" and len(block.text) > _PARAGRAPH:
            break
        cells.append(block.text)
        names += [m.group(0) for m in TITLED_NAME.finditer(block.text)]
    if not names:
        return []
    table_text = " ".join(cells)
    designation = DESIGNATION_ONLY.search(table_text)
    return [
        QPMention(
            span=Span(start=statement.start + phrase.start(), end=statement.start + phrase.end()),
            text=phrase.group(0),
            name=names[0],
            designation=designation.group("des") if designation else None,
            relationship=_first(RELATIONSHIP, statement.text) or _first(RELATIONSHIP, table_text),
            role=_first(ROLE, statement.text),
            professional_org=_first(ORG, statement.text) or _first(ORG, table_text),
            kind=_kind(statement.text),
            block_id=statement.id,
        )
    ]


def detect(document: Document) -> list[QPMention]:
    found: list[QPMention] = []
    for index, block in enumerate(document.blocks):
        mentions = _mentions_in_block(block)
        found += mentions
        if mentions and not any(m.name for m in mentions) and TABLE_FORM.search(block.text):
            found += _table_form(document.blocks, index)
    return found
