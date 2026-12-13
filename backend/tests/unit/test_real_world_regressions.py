"""Regressions from real-world test 1 (docs/real-world-test-2026-12-12.md).

Each test reproduces a format or phrasing seen in a published release, written in our own words.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from retractless.application.check_document import CheckDocument
from retractless.application.engine.classifier import classify
from retractless.application.engine.detectors import (
    drill_table,
    grade_interval,
    lab_mention,
    promotional_terms,
    resource_figure,
    run_detectors,
)
from retractless.application.questions import context_from_answers
from retractless.domain.findings import FindingStatus
from retractless.domain.profile import ProfileFlag
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

REPO = YamlRulePackRepository()


class Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 12, tzinfo=UTC)


def status(text: str, rule_id: str, regime: str = "ca") -> FindingStatus:
    result = CheckDocument(REPO, Clock()).execute(
        parse_text(text), context_from_answers({"regime": regime}), {rule_id}
    )
    findings = result.report.findings
    return findings[0].status if findings else FindingStatus.NA


def flags(text: str) -> set[ProfileFlag]:
    document = parse_text(text)
    return set(classify(document, run_detectors(document), context_from_answers({})).active())


# 1. "exploration targets" meaning drill targets is not an NI 43-101 exploration target
@pytest.mark.parametrize(
    "text",
    [
        "The 15,000 m program will test high-priority exploration targets along the trend.",
        "Initial drilling of regional exploration targets is planned for 2027.",
    ],
)
def test_drill_targets_are_not_exploration_targets(text: str) -> None:
    assert ProfileFlag.EXPLORATION_TARGET not in flags(text)
    assert status(text, "CA-ET-02") is FindingStatus.NA


# 2. Real resource-figure formats
@pytest.mark.parametrize(
    ("text", "tonnes", "grade", "contained"),
    [
        (
            'The deposit hosts an Inferred Mineral Resource of 40.8 million tonnes ("Mt") at an average '
            'gold grade of 2.37 grams per tonne ("g/t"), containing 3.11 million ounces.',
            40.8e6,
            2.37,
            3.11e6,
        ),
        (
            "The Indicated Mineral Resource now contains 2.80 M oz at 0.67 g/t Au (129.5 M tonnes).",
            129.5e6,
            0.67,
            2.80e6,
        ),
        (
            "Indicated 3.64 million (“M”) ounces (“oz”) of gold (“Au”) (167.3 M tonnes at 0.68 g/t Au).",
            167.3e6,
            0.68,
            3.64e6,
        ),
    ],
)
def test_real_resource_formats(text: str, tonnes: float, grade: float, contained: float) -> None:
    [figure] = resource_figure.detect(parse_text(text))
    assert (figure.tonnes, figure.grade, figure.contained) == (tonnes, grade, contained)
    assert status(text, "CA-MR-06") is FindingStatus.PASS
    assert status(text, "GEN-AR-01") is FindingStatus.PASS


# 3. A planned PEA is not PEA results
def test_planned_pea_does_not_need_the_pea_caution() -> None:
    text = (
        "Indicated Mineral Resources are 37.7 Mt at 0.69 g/t Au. This estimate will support a "
        "Preliminary Economic Assessment expected in 2027."
    )
    assert status(text, "CA-PEA-01") is FindingStatus.NA


# 4. Thresholds and lab codes are not drill results
def test_assay_thresholds_are_not_results() -> None:
    text = (
        "Hole AB-26-07 returned 76.2 g/t Au over 0.5 m. Selected assays from AB-26-07 above "
        "1 g/t Au are listed in Table 1. Samples returning >10 g/t Au were re-assayed by fire "
        "assay (FA-550). Reported intervals are core lengths; true widths are unknown."
    )
    assert status(text, "CA-EX-04") is FindingStatus.PASS


# 5. Lab names in capitals; "ore grade" lab method is not the word "ore"
def test_lab_name_in_capitals() -> None:
    [lab] = lab_mention.detect(parse_text("Samples were shipped to MSALABS in Val-d'Or, Québec."))
    assert (lab.name, lab.location) == ("MSALABS", "Val-d'Or, Québec")


def test_ore_grade_lab_method_is_not_ore() -> None:
    text = "Silver over 100 g/t is re-analysed by four-acid digestion with an ore grade AAS finish."
    assert promotional_terms.detect(parse_text(text)) == []
    assert (
        status("Hole AB-1 returned 120 g/t Ag over 2 m. " + text, "CA-LN-01") is FindingStatus.PASS
    )


# 6. A recovery percentage is not a grade
def test_recovery_percent_is_not_a_grade() -> None:
    text = (
        "Indicated Mineral Resources are 37.7 Mt at 0.69 g/t Au, using a gold price of "
        "US$2,000/oz and heap-leach recoveries of 90% gold."
    )
    assert all(g.unit != "%" for g in grade_interval.detect(parse_text(text)))
    assert status(text, "GEN-UN-01") is FindingStatus.PASS


# 7. Tables pasted from web pages
PASTED_TABLE = (
    "Appendix A: Significant intercepts\n\n"
    "Hole ID\tDrill\tCollar Location\tDip\tAzim\tFrom\tTo\tIntercept\tGrade\n\n"
    "\tType\tm E\tm N\tm Z\tdeg\tdeg\t(meters)\t(g/t Au)\t\n\n\n\t\n\t\n\n"
    "AB-01\tDD\t691600\t9473431\t893\t-68\t290\t134.75\t145.00\t10.25\t1.50\n"
    "AB-01\tDD\t\n\t\n\t\n\t169.00\t175.56\t6.56\t0.43\t\n\n"
    "AB-02\tRC\t691617\t9473181\t894\t-63\t290\t173.00\t178.00\t5.00\t0.64\n"
)


def test_pasted_web_table_with_two_row_header() -> None:
    tables, _ = drill_table.detect(parse_text(PASTED_TABLE))
    assert len(tables) == 1
    assert {"hole_id", "easting", "northing", "elevation", "dip", "azimuth", "from", "to"} <= set(
        tables[0].columns
    )


# 8. Rock Tech-style disclosure: foreign-code estimate and deposit-wide contained metal
FOREIGN = (
    "The deposit could become a major lithium mine with an estimated 600,000 tonnes of lithium "
    "carbonate equivalent. According to the Mineral Resource Estimate, the deposit contains an "
    "indicated resource of 426Mt grading 561ppm Li2O and an inferred resource of 864Mt grading "
    "579ppm Li2O.\n\n"
    "| Classification | Tonnage (Mt) | Li2O (ppm) |\n|---|---|---|\n"
    "| Total Indicated | 426.3 | 561 |\n| Total Inferred | 863.7 | 579 |\n\n"
    "The owner reported the estimate under the JORC Code 2012, which may not align with "
    "NI 43-101."
)


def test_foreign_code_named_in_a_later_paragraph_is_caught() -> None:
    assert status(FOREIGN, "CA-FC-01") is FindingStatus.FAIL


def test_deposit_wide_contained_metal_is_caught() -> None:
    assert status(FOREIGN, "CA-MR-04") is FindingStatus.FAIL


def test_district_potential_is_not_contained_metal() -> None:
    text = (
        "Indicated Mineral Resources are 129.5 Mt at 0.67 g/t Au for 2.80 Moz. The district has "
        "potential for over 10,000,000 ounces of gold."
    )
    assert status(text, "CA-MR-04") is FindingStatus.PASS


# 9. More resource formats: thousand ounces, element named only on the ounces, two metals
@pytest.mark.parametrize(
    ("text", "tonnes", "grade", "element", "contained"),
    [
        (
            "Indicated Mineral Resource of 337 thousand (“K”) ounces (“oz”) of gold (“Au”) and 2.63 "
            "million (“M”) oz of silver (“Ag”) (11.3 M tonnes at 0.93 g/t Au and 7.27 g/t Ag).",
            11.3e6,
            0.93,
            "Au",
            337e3,
        ),
        (
            "Indicated Mineral Resource of 3.639 million ounces of gold (167.3 M tonnes at 0.68 g/t).",
            167.3e6,
            0.68,
            "Au",
            3.639e6,
        ),
        (
            "The Indicated Mineral Resource contains 2.80 M oz at 0.67 g/t Au (129.5 M tonnes); the "
            "district has potential for over 10 million ounces.",
            129.5e6,
            0.67,
            "Au",
            2.80e6,
        ),
    ],
)
def test_more_resource_formats(
    text: str, tonnes: float, grade: float, element: str, contained: float
) -> None:
    figure = resource_figure.detect(parse_text(text))[0]
    assert (figure.tonnes, figure.grade, figure.element, figure.contained) == (
        tonnes,
        grade,
        element,
        contained,
    )


def test_second_metal_in_a_resource_sentence_is_not_deposit_wide() -> None:
    text = (
        "The Measured and Indicated Mineral Resource consists of 73.1 Mt grading 79 g/t Ag and "
        "0.66 g/t Au, containing approximately 186 Moz of silver and 1.6 Moz of gold."
    )
    assert status(text, "CA-MR-04") is FindingStatus.PASS


def test_highlight_without_tonnes_is_review_when_the_table_has_it() -> None:
    text = (
        "Highlights: Indicated Mineral Resource of 2.45 Moz Au at 1.00 g/t Au.\n\n"
        "| Category | Tonnes (Mt) | Au (g/t) | Au (koz) |\n|---|---|---|---|\n"
        "| Indicated | 76.2 | 1.00 | 2,450 |"
    )
    assert status(text, "CA-MR-04") is FindingStatus.PASS  # same grade and ounces in the table
    other = (
        "Highlights: Indicated Mineral Resource of 2.45 Moz Au at 1.00 g/t Au. Inferred "
        "Mineral Resources are 10 Mt at 0.9 g/t Au for 289,000 oz."
    )
    assert status(other, "CA-MR-04") is FindingStatus.NEEDS_REVIEW


# --- Real-world test 1b: three releases the fixes above had not seen ----------------------------


def test_title_case_headline_widths() -> None:
    [interval, inner] = grade_interval.detect(
        parse_text(
            "Acme Intersects 2.49 g/t Au Over 8.4 Metres Including 13.40 g/t Au Over 1.0 Metre"
        )
    )
    assert (interval.width, inner.width) == (8.4, 1.0)


@pytest.mark.parametrize("oxide", ["Ga2O3", "Sc2O3", "Y2O3", "B2O3", "Cs2O", "NdPr"])
def test_oxide_grades(oxide: str) -> None:
    [interval] = grade_interval.detect(
        parse_text(f"Hole SL-26-29 returned 282.7 g/t {oxide} over 2.95m.")
    )
    assert (interval.element, interval.width) == (oxide, 2.95)


def test_equivalent_cutoff_is_not_an_equivalent_grade() -> None:
    text = (
        "The 2018 historical estimate used a 0.45 g/t AuEq cut-off (US$1,240/oz Au). Hole AB-1 "
        "returned 1.2 g/t Au over 3.0 m."
    )
    assert ProfileFlag.METAL_EQUIVALENT not in flags(text)
    assert status(text, "CA-RD-04") is FindingStatus.NA


def test_grade_written_as_kg_per_tonne_is_not_a_quantity() -> None:
    text = (
        "Indicated Mineral Resources are 20 Mt at 0.70% TREO. New intervals grade 1.00% TREO "
        "(10kg of rare earth oxides per tonne versus 7kg)."
    )
    assert status(text, "CA-MR-04") is FindingStatus.PASS


def test_company_named_ore_is_not_the_word_ore() -> None:
    text = "Hole AB-1 returned 1.2 g/t Au over 3.0 m. The team includes the Ore Group's geologists."
    assert status(text, "CA-LN-01") is FindingStatus.PASS


def test_headline_highlight_not_repeated_in_body_is_not_a_contradiction() -> None:
    text = (
        "# Acme Reports 0.16% Nb2O5 over 41.8m Including 0.46% Nb2O5 over 2.0m in SL12-12\n\n"
        "Hole SL12-12 returned 0.16% Nb2O5 over 41.8m."
    )
    assert status(text, "GEN-CS-01") is FindingStatus.PASS
    contradiction = (
        "# Acme Reports 0.16% Nb2O5 over 41.8m in SL12-12\n\n"
        "Hole SL12-12 returned 0.19% Nb2O5 over 41.8m."
    )
    assert status(contradiction, "GEN-CS-01") is FindingStatus.FAIL


def test_headline_ounces_without_tonnes_are_not_a_contradiction() -> None:
    text = (
        "# Acme Reports 1.40 Million Ounces of Gold Inferred at 0.54 g/t Gold\n\n"
        "The deposit hosts an Inferred Mineral Resource of 80.5 Mt at 0.54 g/t Au for 1.39 Moz."
    )
    assert status(text, "GEN-CS-01") is FindingStatus.PASS


def test_second_grade_in_a_resource_sentence_is_not_an_assay() -> None:
    text = (
        "According to the Mineral Resource Estimate, the deposit contains an indicated resource "
        "of 426Mt grading 561ppm Li2O and 0.95% B2O3."
    )
    assert ProfileFlag.ASSAY_RESULTS not in flags(text)


def test_percent_in_text_matches_gpt_in_table() -> None:
    text = (
        "Hole SL12-12 returned 0.16% Nb2O5 over 41.8m.\n\n"
        "Hole ID\tFrom (m)\tTo (m)\tLength (m)\tNb2O5 (g/t)\n"
        "SL12-12\t109.2\t151.0\t41.8\t1,630.53\n"
    )
    assert status(text, "GEN-CS-01") is FindingStatus.PASS
    assert status(text, "GEN-UN-01") is FindingStatus.PASS


def test_cutoff_column_in_a_resource_table_is_not_an_assay() -> None:
    text = (
        "Classification\tCut-off\tTonnage (Mt)\tLi2O (ppm)\tB2O3 (%)\n"
        "Indicated\t400 ppm Li2O\t425\t562\t0.93\n"
        "Inferred\t4% B2O3\t1.7\t362.4\t5.23\n"
    )
    assert ProfileFlag.ASSAY_RESULTS not in flags(text)
