"""Regressions from the blind batch in real-world test round 3
(docs/real-world-test-2026-12-12.md). Every case is written in our own words after a format or
phrasing seen in a published release; no release text is stored in the repository.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from retractless.application.check_document import CheckDocument
from retractless.application.engine.certainty import gate
from retractless.application.engine.classifier import classify
from retractless.application.engine.detectors import (
    boilerplate,
    grade_interval,
    lab_mention,
    promotional_terms,
    qp_cp_mention,
    resource_figure,
    resource_table,
    run_detectors,
)
from retractless.application.questions import context_from_answers
from retractless.domain.findings import Finding, FindingStatus
from retractless.domain.profile import ContentProfile, FlagEvidence, ProfileFlag
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

REPO = YamlRulePackRepository()
FAIL, REVIEW, PASS, NA = (
    FindingStatus.FAIL,
    FindingStatus.NEEDS_REVIEW,
    FindingStatus.PASS,
    FindingStatus.NA,
)


class Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 13, tzinfo=UTC)


def finding(text: str, rule_id: str, regime: str = "ca") -> Finding | None:
    result = CheckDocument(REPO, Clock()).execute(
        parse_text(text), context_from_answers({"regime": regime}), {rule_id}
    )
    return result.report.findings[0] if result.report.findings else None


def status(text: str, rule_id: str, regime: str = "ca") -> FindingStatus:
    found = finding(text, rule_id, regime)
    return found.status if found else NA


def profile(text: str, regime: str = "ca") -> ContentProfile:
    document = parse_text(text)
    return classify(document, run_detectors(document), context_from_answers({"regime": regime}))


# --- Crash: a table row shorter than its header -------------------------------------------


def test_short_total_row_does_not_crash_and_lines_up_from_the_right() -> None:
    text = (
        "Category\tMaterial\tTonnes (Mt)\tNi (%)\tContained Ni (t)\n"
        "Indicated\tSoil\t4.20\t0.95\t39,900\n"
        "Inferred\tSoil\t30.0\t0.80\t240,000\n"
        "Total Inferred:\t30.0\t0.80\t240,000\n"
    )
    document = parse_text(text)
    table = next(b for b in document.blocks if b.kind == "table")
    figures = resource_table.table_figures(document, table)
    total = next(f for f in figures if f.text.startswith("Total"))
    assert (total.tonnes, total.grade, total.contained) == (30.0e6, 0.80, 240_000)


# --- The clear-evidence gate ---------------------------------------------------------------


def _fail(rule_id: str) -> Finding:
    rule = next(r for p in REPO.list_packs() for r in p.rules if r.id == rule_id)
    return Finding(rule_id=rule.id, status=FAIL, severity=rule.severity.value, message=rule.message)


def test_gate_demotes_a_fail_triggered_only_by_a_weak_flag() -> None:
    rule = next(r for p in REPO.list_packs() for r in p.rules if r.id == "CA-HE-07")
    weak = ContentProfile(
        flags={ProfileFlag.HISTORICAL_ESTIMATE: FlagEvidence(spans=(), weak=True)}
    )
    document = parse_text("The property hosts historical estimates.")
    demoted = gate(_fail("CA-HE-07"), rule, document, run_detectors(document), weak)
    assert demoted.status is REVIEW
    assert "passing mention" in demoted.notes[-1]


def test_gate_keeps_a_fail_with_a_strong_flag() -> None:
    rule = next(r for p in REPO.list_packs() for r in p.rules if r.id == "CA-HE-07")
    strong = ContentProfile(flags={ProfileFlag.HISTORICAL_ESTIMATE: FlagEvidence(spans=())})
    document = parse_text("A historical estimate of 2 Mt at 3 g/t Au was reported in 1985.")
    kept = gate(_fail("CA-HE-07"), rule, document, run_detectors(document), strong)
    assert kept.status is FAIL


# --- Cause 1: widths written in ways the parser missed -------------------------------------


@pytest.mark.parametrize(
    ("text", "width"),
    [
        ("The 4.00 m interval grading 2.00% Cu runs from 52.00 to 56.00 m in DH-06.", 4.0),
        ("DH-219 returned a broad 13.0-metre interval grading 0.28% U₃O₈.", 13.0),
        ("A 39 m drill intercept averaging 0.50% Cu was cut in hole UD-021.", 39.0),
        ("In DH-31, 1,329.6 g/t Ag was intersected over 1.6 meters.", 1.6),
        ("Chalcopyrite in GS-02 sits within a 1m sample grading 9.87% Cu.", 1.0),
        ("TR-05 returned more than 10 g/t gold over four metres of core.", 4.0),
        (
            "HH-003 cut 80.1 meters (262.8 ft) of silicified breccia at an average grade of "
            "1.08 g/t gold.",
            80.1,
        ),
    ],
)
def test_width_forms(text: str, width: float) -> None:
    intervals = grade_interval.detect(parse_text(text))
    assert intervals[0].width == width


@pytest.mark.parametrize(
    "text",
    [
        "The collar of DH-7 is 500 m north of the discovery hole returned 5 g/t Au.",
        "Hole DH-8 was drilled to 300 m and returned 2.1 g/t Au in a grab sample.",
    ],
)
def test_distances_and_depths_are_not_widths(text: str) -> None:
    assert all(i.width is None for i in grade_interval.detect(parse_text(text)))


def test_true_thickness_wording_counts_as_true_width_statement() -> None:
    text = "DH-3 intersected 12.0 m grading 1.5 g/t Au. True thicknesses are not yet known."
    assert status(text, "CA-EX-04") is PASS


def test_a_length_the_parser_cannot_tie_to_the_grade_is_review_not_fail() -> None:
    text = (
        "Hole DH-09 returned 2.4 g/t Au across a sheared zone some 6 m wide. "
        "Reported widths are core lengths; true widths are not yet known."
    )
    assert status(text, "CA-EX-04") is REVIEW


# --- Cause 2: historical estimates mentioned without figures -------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Drilling at the project has confirmed mineralization larger than historical estimates. "
        "Hole DH-1 cut 3.0 m grading 2.0 g/t Au.",
        "The earlier feasibility study and associated historical reserve estimates should not be "
        "relied on. Hole DH-1 cut 3.0 m grading 2.0 g/t Au.",
    ],
)
def test_historical_mention_without_figures_is_weak(text: str) -> None:
    found = profile(text)
    assert found.has(ProfileFlag.HISTORICAL_ESTIMATE)
    assert found.is_weak(ProfileFlag.HISTORICAL_ESTIMATE)
    assert status(text, "CA-HE-07") is not FAIL


def test_historical_estimate_with_figures_still_fails_without_the_caution() -> None:
    text = "A historical resource of 5 Mt at 1.2% Cu was reported by a prior operator in 1979."
    assert status(text, "CA-HE-07") is FAIL


# --- Cause 3: words inside legal boilerplate ------------------------------------------------

FLS = (
    "Forward-Looking Statements\n\n"
    "This release contains forward-looking statements, including statements regarding test "
    "results, future plans and management estimates. Such statements involve risks and "
    "uncertainties, including negative operating cash flow, and readers should not place undue "
    "reliance on them."
)


def test_management_estimates_in_forward_looking_section_is_not_promotional() -> None:
    assert status("Hole DH-1 cut 3.0 m grading 2.0 g/t Au.\n\n" + FLS, "CA-LN-02") is PASS


def test_one_forward_looking_sentence_does_not_hide_its_paragraph() -> None:
    text = (
        "Hole DH-01 cut 3.0 m grading 2.4 g/t Au. This release contains forward-looking "
        "statements; readers should not place undue reliance on them."
    )
    assert profile(text).has(ProfileFlag.ASSAY_RESULTS)


def test_cash_flow_in_forward_looking_section_does_not_make_economics() -> None:
    assert not profile("Hole DH-1 cut 3.0 m grading 2.0 g/t Au.\n\n" + FLS).has(
        ProfileFlag.ECONOMIC_ANALYSIS
    )


def test_production_targets_in_a_5_19_2_confirmation_is_not_a_production_target() -> None:
    text = (
        "Hole TK-1 returned 13 m @ 5.0 g/t Au from 55 m.\n\n"
        "The Company confirms that it is not aware of any new information or data that "
        "materially affects the information included in previous announcements and that all "
        "material assumptions underpinning any production targets continue to apply and have "
        "not materially changed."
    )
    assert not profile(text, "au").has(ProfileFlag.PRODUCTION_TARGET)


def test_figures_in_the_same_paragraph_as_a_confirmation_still_count() -> None:
    text = (
        "The Exploration Target of 20–30 Mt at 1.2–1.6% Li2O was first reported on 3 March 2025. "
        "The Company confirms that it is not aware of any new information or data that "
        "materially affects the information included in the original market announcement."
    )
    zones = list(boilerplate.detect(parse_text(text)))
    assert zones
    assert all("20–30 Mt" not in p.text for p in zones)
    assert profile(text, "au").has(ProfileFlag.EXPLORATION_TARGET)


@pytest.mark.parametrize(
    "text",
    [
        "Gold is analysed by method AU-AA25 (Ore Grade Au 30 g Fire Assay AA Finish).",
        "Mining costs are US$6.70/t ore and US$5.48/t waste.",
        "Crushing and ore handling account for C$18.7 million.",
    ],
)
def test_ore_in_lab_methods_and_cost_idioms_is_not_flagged(text: str) -> None:
    hits = [p for p in promotional_terms.detect(parse_text(text)) if p.category == "ore_term"]
    assert hits == []


def test_ore_in_past_production_is_not_flagged() -> None:
    text = (
        "Hole DH-1 cut 3.0 m grading 2.0 g/t Au. The old mine produced 5,000 ounces of gold from "
        "11,000 tons of skarn ore milled (Smith, 1984)."
    )
    assert status(text, "CA-LN-01") is PASS


def test_company_description_alone_cannot_fail_the_qp_rules() -> None:
    text = (
        "The Company announces a private placement of up to C$2.5 million.\n\n"
        "The Company's mission is to advance its PEA-stage gold project and its gold mill."
    )
    assert status(text, "CA-QP-01") is not FAIL
    assert status(text, "CA-QP-02") is not FAIL


# --- Cause 4: ASX announcements ------------------------------------------------------------


def test_cp_statement_with_name_far_from_the_phrase() -> None:
    text = (
        "The information in this announcement that relates to Exploration Results is based upon, "
        "and fairly represents, information and supporting documentation compiled by Mr Alan "
        "Brooks BSc (Hons). Mr Brooks is an employee of the Company and is a Member of the "
        "Australasian Institute of Mining and Metallurgy and has sufficient experience relevant "
        "to the style of mineralisation and to the activity being undertaken to qualify as a "
        "Competent Person as defined in the 2012 Edition of the JORC Code."
    )
    assert any(m.name == "Mr Alan Brooks" for m in qp_cp_mention.detect(parse_text(text)))


def test_cp_statement_laid_out_as_a_table() -> None:
    text = (
        "The information in this announcement that relates to Exploration Results and Mineral "
        "Resources is based on, and fairly represents, information prepared by the Competent "
        "Person whose name appears in the same row, who is an employee of or independent "
        "consultant to the Company and is a Member or Fellow of the AusIMM or the AIG.\n\n"
        "Activity\n\nCompetent Person\n\nMembership\n\n"
        "Exploration Results\n\nMr Alan Brooks (Employee)\n\nAusIMM\n\n"
        "Mineral Resources\n\nMs Dana Hollis (Consultant)\n\nAIG"
    )
    mentions = qp_cp_mention.detect(parse_text(text))
    assert any(m.name == "Mr Alan Brooks" and m.professional_org for m in mentions)


def test_previously_reported_resources_need_no_new_table_1() -> None:
    text = (
        "Hole TK-1 returned 13 m @ 5.0 g/t Au from 55 m, down hole width, true width not known.\n\n"
        "*Refer to the Company's Prospectus dated 14 May 2021 and ASX announcement dated "
        "8 September 2025. Total Mineral Resources include 1,049koz Au (39.7Mt @ 0.82 g/t Au) in "
        "the Indicated category."
    )
    assert status(text, "AU-MR-04", "au") is NA


def test_a_scoping_study_that_is_only_starting_cannot_fail() -> None:
    text = (
        "Scoping Study Begins for Underground Mine Feed\n\n"
        "The Scoping Study will evaluate feeding the underground resource to the existing mill."
    )
    assert status(text, "AU-SS-01", "au") is not FAIL


def test_date_in_the_table_title_is_an_effective_date() -> None:
    text = (
        "Table 2 - Deposit Mineral Resources Estimate (October 2026)\n\n"
        "Indicated Mineral Resources of 8.9 Mt at 0.51 g/t Au for 148 koz."
    )
    assert status(text, "GEN-DT-01", "au") is PASS


# --- Cause 5: resource and cost tables -----------------------------------------------------


def test_cost_table_is_not_a_resource_table() -> None:
    text = (
        "Area\tUS$M\tUS$/t\tUS$/oz recovered\n"
        "Open pit (direct)\t217.1\t123.58\t1,024\n"
        "Total operating cost\t1,280.8\t197.08\t2,061\n"
    )
    document = parse_text(text)
    table = next(b for b in document.blocks if b.kind == "table")
    assert resource_table.table_figures(document, table) == []


def test_contained_metal_pairs_with_its_own_metal() -> None:
    text = (
        "272 Mt of Measured Mineral Resources total 2.61 billion pounds (Blb) of copper "
        "equivalent (CuEq) at 0.44% CuEq, including 1.11 Blb of copper and 35.6 million pounds "
        "(Mlb) of cobalt."
    )
    figure = resource_figure.detect(parse_text(text))[0]
    assert (figure.element, figure.contained) == ("CuEq", 2.61e9)


def test_contained_tonnes_are_not_the_resource_tonnage() -> None:
    text = (
        "The deposit hosts 609 Mt in the Measured and Indicated categories (containing "
        "approximately 17,510 tonnes of scandium) and 504 Mt in the Inferred category."
    )
    tonnes = {f.category: f.tonnes for f in resource_figure.detect(parse_text(text))}
    assert tonnes == {"measured_indicated": 609e6, "inferred": 504e6}


def test_figures_written_before_their_category() -> None:
    text = (
        "The deposits hold 16.8 Mt at 3.02 g/t Au for 1.63 Moz of Measured & Indicated Mineral "
        "Resources, plus 15.6 Mt at 4.32 g/t Au for 2.17 Moz of Inferred Mineral Resources."
    )
    figures = {
        f.category: (f.tonnes, f.grade, f.contained)
        for f in resource_figure.detect(parse_text(text))
    }
    assert figures == {
        "measured_indicated": (16.8e6, 3.02, 1.63e6),
        "inferred": (15.6e6, 4.32, 2.17e6),
    }


def test_cut_off_grade_is_not_the_estimate_grade() -> None:
    text = "Inferred Mineral Resources of 503 Mt at a 0.2% copper equivalent (CuEq) cut-off grade."
    assert resource_figure.detect(parse_text(text))[0].grade is None


def test_section_rows_keep_a_pasted_resource_table_together() -> None:
    text = (
        "Category\tTonnes\tAu grade (g/t)\tContained Au (oz)\n"
        "Open Pit: cut-off grade 0.60 g/t Au\n"
        "Measured\t1,288,000\t5.35\t221,600\n"
        "Inferred\t118,700\t5.75\t21,950\n"
    )
    tables = [b for b in parse_text(text).blocks if b.kind == "table"]
    assert len(tables) == 1
    assert tables[0].table
    assert tables[0].table[0][0] == "Category"


# --- Cause 6: laboratory names and places -------------------------------------------------


@pytest.mark.parametrize(
    ("text", "place"),
    [
        (
            "Samples were sent to SGS South Africa (Randfontein), an accredited laboratory.",
            "Randfontein",
        ),
        ("Samples go to the Whitehorse-based prep facility of ALS Global.", "Whitehorse"),
        ("Pulps are then shipped by ALS to the Vancouver (Langley) facility.", "Vancouver"),
        (
            "Half core is sent to SRC Geoanalytical Laboratories (an accredited facility) in "
            "Saskatoon, SK for analysis.",
            "Saskatoon, SK",
        ),
    ],
)
def test_lab_places(text: str, place: str) -> None:
    assert lab_mention.detect(parse_text(text))[0].location == place


def test_accreditation_in_brackets_is_not_a_place() -> None:
    assert (
        lab_mention.detect(parse_text("Samples were analysed by ALS (ISO 17025)."))[0].location
        is None
    )


# --- Cause 7: lab rule on releases without assay results -----------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "The open pit has an average mined grade of 1.9 g/t Au over the life of mine.",
        "Underground Mineral Resources use a cut-off grade of 1.92 g/t Au for stopes and "
        "1.43 g/t Au for marginal material.",
        "Table 1: Mineral Resources at a 0.2% CuEq Cut-Off, effective 4 February 2026.",
        "Internal estimates indicate that the material contains an average of 9.4% MgO and "
        "2.3% K2O.",
    ],
)
def test_grades_that_are_not_sample_results(text: str) -> None:
    assert not profile(text).has(ProfileFlag.ASSAY_RESULTS)


def test_threshold_with_a_width_is_not_a_result() -> None:
    text = "All four holes returned intercepts greater than 1.00 g/t Au over 1.0 m."
    assert not profile(text).has(ProfileFlag.ASSAY_RESULTS)


# --- Cause 8 and a miss: consistency -------------------------------------------------------


def test_one_deposit_and_all_deposits_are_not_compared() -> None:
    text = (
        "North Zone Indicated Mineral Resources rise to 8.95 Mt at 1.03% Cu\n\n"
        "The total Mineral Resource estimate for both mines is now 8.95 Mt Indicated and "
        "41.95 Mt Inferred at 0.84% Cu.\n\n"
        "Inferred Mineral Resources increase to 9.48 Mt at 1.21% Cu."
    )
    assert status(text, "GEN-CS-01") is PASS


def test_headline_rounding_is_not_a_contradiction() -> None:
    text = (
        "45.4 Mt of Inferred @ 0.84% Ni\n\n"
        "Category\tTonnes (Mt)\tNi (%)\n"
        "Inferred\t35.17\t0.79\n"
        "Total Inferred\t45.43\t0.84\n"
    )
    assert status(text, "GEN-CS-01") is PASS


def test_same_grade_and_metal_with_different_tonnage_is_flagged() -> None:
    text = (
        "Updated estimate: 503 Mt of Inferred Resources at 0.41% CuEq containing 4.57 billion "
        "lbs CuEq\n\n"
        "509 Mt of Inferred Mineral Resources, expressed in contained metal, total 4.57 Blb of "
        "0.41% CuEq."
    )
    assert status(text, "GEN-CS-01") is FAIL


# --- Cause 10: dips ------------------------------------------------------------------------


def test_plural_dips_count() -> None:
    text = (
        "Hole DH-22 returned 21.0 m grading 0.08% Cu from 321 to 342 m. Collar coordinates are "
        "in the project grid; azimuths and dips are collar orientations."
    )
    found = finding(text, "CA-EX-03")
    assert found is not None
    assert "dip" not in found.missing_items
