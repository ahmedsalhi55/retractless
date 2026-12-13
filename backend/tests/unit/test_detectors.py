"""M2: unit tests for every detector example in SPEC section 9 (plus edge cases from section 14)."""

from __future__ import annotations

import pytest

from retractless.application.engine.detectors import (
    adjacent_property,
    code_mentions,
    dates,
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
    run_detectors,
    study_mentions,
    units,
    visual_estimate,
)
from retractless.application.engine.sentences import sentence_spans
from retractless.infrastructure.parsers import parse_text


def doc(text: str):  # type: ignore[no-untyped-def]
    return parse_text(text)


# --- grade_interval -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "value", "unit", "element", "width", "wunit"),
    [
        ("12.4 g/t Au over 3.0 m", 12.4, "g/t", "Au", 3.0, "m"),
        ("3.0 m @ 12.4 g/t Au", 12.4, "g/t", "Au", 3.0, "m"),
        ("1.25% Cu across 10.5 metres", 1.25, "%", "Cu", 10.5, "m"),
        ("0.35 oz/t Au over 5 ft", 0.35, "oz/t", "Au", 5.0, "ft"),
        ("2,450 ppm Li2O over 14 m", 2450.0, "ppm", "Li2O", 14.0, "m"),
        ("14 m at 1.2 % Li2O", 1.2, "%", "Li2O", 14.0, "m"),
        ("12.4 grams per tonne gold over 3.0 metres", 12.4, "g/t", "Au", 3.0, "m"),
        ("5.1 gpt Au over 2.5 m", 5.1, "g/t", "Au", 2.5, "m"),
        ("0.35 opt Au over 5 feet", 0.35, "oz/t", "Au", 5.0, "ft"),
    ],
)
def test_grade_interval_examples(
    text: str, value: float, unit: str, element: str, width: float, wunit: str
) -> None:
    [fact] = grade_interval.detect(doc(f"Hole AB-25-01 returned {text}."))
    assert (fact.value, fact.unit, fact.element, fact.width, fact.width_unit) == (
        value,
        unit,
        element,
        width,
        wunit,
    )
    assert fact.hole_id == "AB-25-01"


@pytest.mark.parametrize(
    ("sentence", "is_true", "note_part"),
    [
        ("12.4 g/t Au over 3.0 m (true width).", True, "true width"),
        ("12.4 g/t Au over an estimated true width of 3.0 m.", True, "true width"),
        ("12.4 g/t Au over 3.0 m (core length).", False, "core length"),
        ("12.4 g/t Au over 3.0 m down hole length.", False, "down hole length"),
        ("12.4 g/t Au over 3.0 m downhole width.", False, "downhole width"),
        ("12.4 g/t Au over 3.0 m; true width is not known.", False, "true width is not known"),
        ("12.4 g/t Au over 3.0 m.", None, None),
    ],
)
def test_width_wording(sentence: str, is_true: bool | None, note_part: str | None) -> None:
    [fact] = grade_interval.detect(doc(sentence))
    assert fact.is_true_width is is_true
    assert (fact.width_note or None) == note_part or (note_part or "") in (fact.width_note or "")


def test_grade_without_width_and_hole_after() -> None:
    facts = grade_interval.detect(
        doc("Grab samples returned up to 25.1 g/t Au. 1.9 g/t Au in hole GD-25-03.")
    )
    assert [f.width for f in facts] == [None, None]
    assert facts[1].hole_id == "GD-25-03"


def test_including_interval_and_en_dash_and_commas() -> None:
    facts = grade_interval.detect(
        doc("1,234.5 g/t Ag over 1.0 m, including 2,050 g/t Ag over 0.5 m.")
    )
    assert [(f.value, f.width) for f in facts] == [(1234.5, 1.0), (2050.0, 0.5)]


# --- metal_equivalent -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "base"),
    [
        ("5.2 g/t AuEq", "Au"),
        ("1.9% CuEq", "Cu"),
        ("245 g/t AgEq", "Ag"),
        ("4.1% ZnEq", "Zn"),
        ("1.4% Li2O eq", "Li2O"),
        ("2.0 g/t gold equivalent", "Au"),
        ("0.8% copper-equivalent", "Cu"),
        ("3.3 g/t Au Eq", "Au"),
    ],
)
def test_metal_equivalent_examples(text: str, base: str) -> None:
    [fact] = metal_equivalent.detect(doc(f"The hole returned {text} over 8 m."))
    assert fact.base_element == base
    assert fact.value is not None


# --- resource_figure ------------------------------------------------------------------------


def test_resource_figure_spec_example() -> None:
    [fact] = resource_figure.detect(
        doc("Indicated Mineral Resource of 2.1 Mt at 5.4 g/t Au for 365,000 oz.")
    )
    assert (fact.category, fact.kind, fact.tonnes, fact.grade, fact.element) == (
        "indicated",
        "resource",
        2.1e6,
        5.4,
        "Au",
    )
    assert (fact.contained, fact.contained_unit) == (365000.0, "oz")


@pytest.mark.parametrize(
    ("text", "category", "kind"),
    [
        ("Measured Resources of 1.0 Mt at 2.0 g/t Au.", "measured", "resource"),
        ("Inferred resources of 3 Mt at 1 g/t Au.", "inferred", "resource"),
        ("Proven Reserves of 4.0 Mt at 1.1% Cu.", "proven", "reserve"),
        ("Proved Ore Reserves of 4.0 Mt at 1.1% Cu.", "proven", "reserve"),
        ("Probable Ore Reserves of 12.4 Mt at 0.52% Cu for 142 Mlb copper.", "probable", "reserve"),
        ("M&I resources of 8.1 Mt at 2.2 g/t Au.", "measured_indicated", "resource"),
        ("MI&I resources now total 2.4 Moz gold.", "mii", "resource"),
        (
            "Measured and Indicated Mineral Resources total 8.1 Mt at 2.2 g/t Au.",
            "measured_indicated",
            "resource",
        ),
        ("Proven and Probable Reserves of 10 Mt at 1.5 g/t Au.", "proven_probable", "reserve"),
        (
            "Total Measured, Indicated and Inferred Mineral Resource of 12.5 Mt at 1.8 g/t Au.",
            "mii",
            "resource",
        ),
    ],
)
def test_resource_categories(text: str, category: str, kind: str) -> None:
    facts = resource_figure.detect(doc(text))
    assert [(f.category, f.kind) for f in facts] == [(category, kind)]


def test_resource_two_categories_in_one_sentence() -> None:
    facts = resource_figure.detect(
        doc(
            "Indicated Mineral Resources of 10.2 Mt at 1.9 g/t Au for 623,000 oz and Inferred Mineral "
            "Resources of 2.3 Mt at 1.4 g/t Au for 104,000 oz."
        )
    )
    assert [(f.category, f.tonnes, f.contained) for f in facts] == [
        ("indicated", 10.2e6, 623000.0),
        ("inferred", 2.3e6, 104000.0),
    ]


def test_verb_indicated_is_not_a_category() -> None:
    assert resource_figure.detect(doc("Drilling indicated 12.4 g/t Au over 3.0 m.")) == []


def test_resource_table_with_units_in_headers() -> None:
    facts = resource_table.detect(
        doc(
            "| Category | Tonnes (Mt) | Au (g/t) | Au (koz) |\n|---|---|---|---|\n"
            "| Indicated | 2.1 | 5.4 | 365 |\n| Inferred | 1.5 | 1.7 | 82 |\n| Total | 3.6 | 4.3 | 447 |"
        )
    )
    assert [(f.category, f.tonnes, f.grade, f.contained) for f in facts] == [
        ("indicated", 2.1e6, 5.4, 365000.0),
        ("inferred", 1.5e6, 1.7, 82000.0),
        ("total", 3.6e6, 4.3, 447000.0),
    ]


# --- qp_cp_mention --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "name", "designation"),
    [
        (
            "reviewed and approved by Jane Doe, P.Geo., VP Exploration, a qualified person.",
            "Jane Doe",
            "P.Geo.",
        ),
        (
            "John Smith, P.Eng., an independent qualified person, approved it.",
            "John Smith",
            "P.Eng.",
        ),
        ("Marie Tremblay, géo., is the qualified person.", "Marie Tremblay", "géo."),
        ("Luc Côté, ing., is the QP.", "Luc Côté", "ing."),
        (
            "Mr John Smith, MAusIMM, a Competent Person, employed by the Company.",
            "Mr John Smith",
            "MAusIMM",
        ),
        ("Dr. Sarah Lee, MAIG, is a Competent Person and a consultant.", "Dr. Sarah Lee", "MAIG"),
        ("Ann Brown, FAusIMM, is a Competent Person.", "Ann Brown", "FAusIMM"),
    ],
)
def test_qp_cp_examples(text: str, name: str, designation: str) -> None:
    [fact] = qp_cp_mention.detect(doc(text))
    assert (fact.name, fact.designation) == (name, designation)


def test_qp_without_name_and_relationship() -> None:
    [fact] = qp_cp_mention.detect(doc("The information was approved by a qualified person."))
    assert fact.name is None
    assert fact.role == "approved"
    assert fact.relationship is None


def test_cp_kind_and_org() -> None:
    [fact] = qp_cp_mention.detect(
        doc(
            "The information is based on information compiled by Ann Brown, a Competent Person who is "
            "a Member of the Australian Institute of Geoscientists and a full-time employee of the Company."
        )
    )
    assert fact.kind == "cp"
    assert fact.name == "Ann Brown"
    assert fact.professional_org == "Australian Institute of Geoscientists"
    assert fact.relationship == "full-time employee"


# --- lab_mention ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "name", "location"),
    [
        (
            "Samples were sent to ALS in Vancouver, British Columbia.",
            "ALS",
            "Vancouver, British Columbia",
        ),
        (
            "SGS Canada in Lakefield, Ontario analysed the samples.",
            "SGS Canada",
            "Lakefield, Ontario",
        ),
        ("Bureau Veritas in Perth performed the assays.", "Bureau Veritas", "Perth"),
        ("Actlabs at Ancaster, Ontario prepared the pulps.", "Actlabs", "Ancaster, Ontario"),
        ("MSALabs in Langley, BC.", "MSALabs", "Langley, BC"),
        (
            "Intertek Genalysis in Perth, Western Australia.",
            "Intertek Genalysis",
            "Perth, Western Australia",
        ),
        ("AGAT Laboratories in Mississauga.", "AGAT Laboratories", "Mississauga"),
        ("Assays were completed by ALS.", "ALS", None),
    ],
)
def test_lab_examples(text: str, name: str, location: str | None) -> None:
    [fact] = lab_mention.detect(doc(text))
    assert (fact.name, fact.location) == (name, location)


# --- money_figure ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "amount", "currency", "kind"),
    [
        ("The deposit holds $1.2 billion of gold in the ground.", 1.2e9, "$", "in_situ_value"),
        ("The after-tax NPV is US$450M.", 450e6, "US$", "economic"),
        ("Initial capital of C$320 million.", 320e6, "C$", "economic"),
        ("A gross value of A$2.5 billion in-situ.", 2.5e9, "A$", "in_situ_value"),
        ("Using a gold price of US$1,800/oz.", 1800.0, "US$", "price"),
        ("The company has $5 million in cash.", 5e6, "$", "other"),
    ],
)
def test_money_examples(text: str, amount: float, currency: str, kind: str) -> None:
    [fact] = money_figure.detect(doc(text))
    assert (fact.amount, fact.currency, fact.context_kind) == (amount, currency, kind)


# --- economic_terms / study_mentions / code_mentions ---------------------------------------


def test_economic_terms() -> None:
    text = (
        "NPV, IRR, payback period, after-tax, pre-tax, capex, capital cost, opex, AISC, "
        "cash flow, LOM, mine life and production rate."
    )
    terms = [f.term for f in economic_terms.detect(doc(text))]
    assert terms == [
        "npv",
        "irr",
        "payback",
        "after_tax",
        "pre_tax",
        "capex",
        "capex",
        "opex",
        "aisc",
        "cash_flow",
        "lom",
        "mine_life",
        "production_rate",
    ]


@pytest.mark.parametrize(
    ("text", "study"),
    [
        ("The PEA", "pea"),
        ("a preliminary economic assessment", "pea"),
        ("the scoping study", "scoping"),
        ("a pre-feasibility study", "pfs"),
        ("the PFS", "pfs"),
        ("a feasibility study", "fs"),
        ("the FS", "fs"),
        ("a production decision", "production_decision"),
        ("the decision to commence production", "production_decision"),
    ],
)
def test_study_mentions(text: str, study: str) -> None:
    assert [f.study for f in study_mentions.detect(doc(text + "."))] == [study]


def test_prefeasibility_is_not_feasibility() -> None:
    assert [f.study for f in study_mentions.detect(doc("A prefeasibility study."))] == ["pfs"]


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("NI 43-101", "NI 43-101"),
        ("the JORC Code", "JORC"),
        ("SAMREC", "SAMREC"),
        ("S-K 1300", "S-K 1300"),
        ("PERC", "PERC"),
        ("historical estimate", "historical"),
        ("historic resources", "historical"),
        ("non-compliant", "non_compliant"),
        ("not NI 43-101 compliant", "non_compliant"),
    ],
)
def test_code_mentions(text: str, code: str) -> None:
    assert [f.code for f in code_mentions.detect(doc(f"This {text} item."))] == [code]


def test_historic_mine_is_not_an_estimate() -> None:
    assert code_mentions.detect(doc("The historic mine produced gold.")) == []


def test_dates() -> None:
    facts = dates.detect(
        doc("The estimate has an effective date of June 30, 2025. Drilled in March 2025.")
    )
    assert [(f.kind, f.date_text) for f in facts] == [
        ("effective", "June 30, 2025"),
        ("other", "March 2025"),
    ]


# --- exploration_target / visual_estimate --------------------------------------------------


def test_exploration_target_ranges() -> None:
    [fact] = exploration_target.detect(doc("An exploration target of 20–30 Mt at 1.2–1.6% Li2O."))
    assert (fact.tonnes_low, fact.tonnes_high, fact.grade_low, fact.grade_high) == (
        20e6,
        30e6,
        1.2,
        1.6,
    )
    assert fact.has_tonnes_range
    assert fact.has_grade_range


def test_exploration_target_single_values() -> None:
    [fact] = exploration_target.detect(doc("The Exploration Target of 20 Mt at 1.5% Li2O."))
    assert not fact.has_tonnes_range
    assert not fact.has_grade_range


@pytest.mark.parametrize(
    "text",
    [
        "The exploration target is large.",
        "a target of 10 to 15 Mt nearby",
        "with potential of 5–8 Mt in the east",
    ],
)
def test_exploration_target_phrases(text: str) -> None:
    assert exploration_target.detect_phrases(doc(text))


@pytest.mark.parametrize(
    "text",
    [
        "visual estimate",
        "visually estimated",
        "visible gold",
        "5% sulphides",
        "3–5% chalcopyrite",
        "spodumene observed",
        "observed abundant spodumene",
    ],
)
def test_visual_estimate(text: str) -> None:
    assert visual_estimate.detect(doc(f"Core shows {text} in places."))


def test_core_photo_caption() -> None:
    [fact] = visual_estimate.detect(doc("Figure 2: Drill core from hole AB-25-01."))
    assert fact.term == "core_photo_caption"


# --- drill_table ----------------------------------------------------------------------------


def test_drill_table_columns_and_rows() -> None:
    text = (
        "| Hole ID | Easting | Northing | RL | Dip | Azimuth | From (m) | To (m) | Width (m) "
        "| Depth | EOH (m) | Au (g/t) |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n"
        "| AB-1 | 512300 | 6123400 | 350 | -60 | 045 | 10.0 | 13.0 | 3.0 | 10 | 250 | 12.4 |"
    )
    tables, intervals = drill_table.detect(doc(text))
    assert tables[0].columns == [
        "hole_id",
        "easting",
        "northing",
        "elevation",
        "dip",
        "azimuth",
        "from",
        "to",
        "width",
        "depth",
        "end_of_hole",
        "grade",
    ]
    assert [(i.hole_id, i.value, i.width) for i in intervals] == [("AB-1", 12.4, 3.0)]


def test_drill_table_width_from_from_to_and_feet() -> None:
    text = "Hole\tFrom (ft)\tTo (ft)\tAu (oz/t)\nA-1\t10\t25\t0.35\n"
    _, intervals = drill_table.detect(doc(text))
    assert [(i.width, i.width_unit, i.unit) for i in intervals] == [(15.0, "ft", "oz/t")]


def test_non_drill_table_ignored() -> None:
    assert drill_table.detect(doc("| Name | Role |\n|---|---|\n| A | B |"))[0] == []


# --- phrases --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "word",
    [
        "will",
        "expects",
        "anticipates",
        "plans to",
        "intends",
        "estimates that",
        "forecast",
        "forward-looking",
        "targets first",
    ],
)
def test_forward_looking(word: str) -> None:
    assert forward_looking.detect(doc(f"The company {word} production."))


def test_resource_estimates_noun_is_not_forward_looking() -> None:
    assert not forward_looking.detect(doc("The resource estimates are shown."))


@pytest.mark.parametrize(
    "text",
    [
        "adjacent",
        "neighbouring",
        "neighboring",
        "nearby",
        "along strike",
        "contiguous",
        "next to Big Mining Corp",
    ],
)
def test_adjacent_property(text: str) -> None:
    assert adjacent_property.detect(doc(f"The claims are {text} here."))


@pytest.mark.parametrize("text", ["compared to", "similar to", "its peers"])
def test_peer_comparison(text: str) -> None:
    assert peer_comparison.detect(doc(f"Grades are high {text} others."))


def test_peer_table() -> None:
    facts = peer_comparison.detect(
        doc(
            "| Company | Deposit | Resource |\n|---|---|---|\n| Acme Corp | A | 1 Moz |\n| Beta Ltd | B | 2 Moz |"
        )
    )
    assert [f.term for f in facts] == ["peer_table"]


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("world-class", "promotional"),
        ("spectacular", "promotional"),
        ("exceptional", "promotional"),
        ("bonanza", "promotional"),
        ("production ready", "promotional"),
        ("game-changing", "promotional"),
        ("management estimate", "promotional"),
        ("single digit", "vague_digit"),
        ("double-digit", "vague_digit"),
        ("ore", "ore_term"),
        ("orebody", "ore_term"),
    ],
)
def test_promotional_terms(text: str, category: str) -> None:
    facts = promotional_terms.detect(doc(f"A {text} result."))
    assert [f.category for f in facts] == [category]


def test_ore_reserve_is_not_flagged_as_ore() -> None:
    assert promotional_terms.detect(doc("The Ore Reserve is 2 Mt.")) == []


@pytest.mark.parametrize(
    ("text", "unit", "dimension"),
    [
        ("5 g/t", "g/t", "grade"),
        ("5 gpt", "g/t", "grade"),
        ("5 ppm", "ppm", "grade"),
        ("5 ppb", "ppb", "grade"),
        ("5%", "%", "grade"),
        ("5 oz/t", "oz/t", "grade"),
        ("5 opt", "oz/t", "grade"),
        ("5 lb", "lb", "metal"),
        ("5 Mt", "Mt", "mass"),
        ("5 kt", "kt", "mass"),
        ("5 t", "t", "mass"),
        ("5 oz", "oz", "metal"),
        ("5 Moz", "Moz", "metal"),
        ("5 koz", "koz", "metal"),
        ("5 m", "m", "length"),
        ("5 ft", "ft", "length"),
    ],
)
def test_units(text: str, unit: str, dimension: str) -> None:
    [fact] = units.detect(doc(f"About {text} here."))
    assert (fact.unit, fact.dimension) == (unit, dimension)


# --- sentences + integration ------------------------------------------------------------------


def test_sentence_splitter_keeps_designations_and_decimals() -> None:
    text = "Jane Doe, P.Geo. VP approved it. Grades were 12.4 g/t Au. Next one, e.g. this."
    spans = sentence_spans(text)
    assert [text[s.start : s.end] for s in spans] == [
        "Jane Doe, P.Geo. VP approved it.",
        "Grades were 12.4 g/t Au.",
        "Next one, e.g. this.",
    ]


def test_sentence_splitter_splits_after_units_but_not_initials() -> None:
    text = "Hole A intersected 3.0 m. Hole B returned 2 g/t Au. Approved by J. Smith today."
    spans = sentence_spans(text)
    assert [text[s.start : s.end] for s in spans] == [
        "Hole A intersected 3.0 m.",
        "Hole B returned 2 g/t Au.",
        "Approved by J. Smith today.",
    ]


def test_run_detectors_returns_all_fact_types() -> None:
    facts = run_detectors(
        doc(
            "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m. Jane Doe, P.Geo., an employee, is the "
            "qualified person. Samples went to ALS in Vancouver. Indicated Mineral Resource of 2.1 Mt at "
            "5.4 g/t Au for 365,000 oz. The PEA NPV is US$450M. NI 43-101."
        )
    )
    assert facts.grade_intervals
    assert facts.qp_mentions
    assert facts.lab_mentions
    assert facts.resource_figures
    assert facts.study_mentions
    assert facts.money_figures
    assert facts.code_mentions
    assert facts.units


@pytest.mark.parametrize(
    "text",
    [
        "we fing 3kg of gold in a river",
        "50 oz of silver",
        "2 tonnes of copper",
        "12 kg gold nuggets",
        "1,200 ounces of placer gold",
        "3.5 carats of diamonds",
    ],
)
def test_metal_quantity(text: str) -> None:
    assert metal_quantity.detect(doc(text))


@pytest.mark.parametrize("text", ["12.4 g/t Au over 3 m", "a 3 kg sample bag", "5 km of strike"])
def test_metal_quantity_negatives(text: str) -> None:
    assert metal_quantity.detect(doc(text)) == []
