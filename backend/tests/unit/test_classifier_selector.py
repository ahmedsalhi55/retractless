"""M4: every content-profile flag, the rule selector per regime, and the 4 user questions."""

from __future__ import annotations

import pytest

from retractless.application.engine.classifier import classify
from retractless.application.engine.detectors import run_detectors
from retractless.application.engine.selector import select_rules
from retractless.application.questions import QUESTIONS, context_from_answers
from retractless.domain.profile import ContentProfile, ProfileFlag, Regime
from retractless.domain.rules import DocType
from retractless.infrastructure.parsers import parse_text
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

F = ProfileFlag


def profile_of(text: str, regime: str = "both") -> ContentProfile:
    document = parse_text(text)
    context = context_from_answers({"regime": regime})
    return classify(document, run_detectors(document), context)


FLAG_CASES = [
    (F.SCIENTIFIC_TECHNICAL, "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."),
    (F.EXPLORATION_INFO, "The 2026 drill program will start in March."),
    (F.ASSAY_RESULTS, "Grab samples returned up to 25.1 g/t Au."),
    (F.DRILLING_RESULTS, "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."),
    (F.RESOURCES, "Indicated Mineral Resources are 2.0 Mt at 1.1 g/t Au."),
    (F.RESERVES, "Probable Mineral Reserves are 3.1 Mt at 1.8 g/t Au."),
    (F.ECONOMIC_ANALYSIS, "The study shows an after-tax NPV of US$450M."),
    (F.PEA, "The PEA was completed."),
    (F.SCOPING_STUDY, "The Scoping Study was completed."),
    (F.PFS_FS_TERMS, "The pre-feasibility study was completed."),
    (F.PRODUCTION_DECISION, "The board made a production decision."),
    (F.EXPLORATION_TARGET, "An exploration target of 20–30 Mt was defined."),
    (F.HISTORICAL_ESTIMATE, "A historical estimate of 2 Mt at 3 g/t Au exists."),
    (F.METAL_EQUIVALENT, "Hole SV-24-11 returned 245 g/t AgEq over 8.0 m."),
    (F.VISUAL_ESTIMATE, "Visual estimates show 5% chalcopyrite."),
    (F.PRODUCTION_TARGET, "The production target is 100,000 oz per year."),
    (F.FORECAST_FINANCIALS, "Revenue of A$1.2 billion is forecast."),
    (F.ADJACENT_PROPERTY, "The claims are adjacent to Big Mining's mine."),
    (F.PEER_COMPARISON, "Grades are high compared to peers."),
    (F.FORWARD_LOOKING, "The Company expects to start drilling."),
    (F.TECHNICAL_REPORT_FILED, "Acme has filed a technical report on SEDAR+."),
    (
        F.STREAMLINED_CP_STATEMENT,
        "The Company is not aware of any new information or data that materially affects it.",
    ),
    (F.HEADLINE_PRESENT, "# Acme Reports Results\n\nBody text."),
]


@pytest.mark.parametrize(("flag", "text"), FLAG_CASES, ids=[f.value for f, _ in FLAG_CASES])
def test_each_flag_is_set_with_evidence(flag: ProfileFlag, text: str) -> None:
    profile = profile_of(text)
    assert profile.has(flag)
    assert profile.spans(flag)


def test_every_flag_has_a_case() -> None:
    covered = {flag for flag, _ in FLAG_CASES} | {F.FOREIGN_CODE_ESTIMATE}
    assert covered == set(ProfileFlag)


def test_foreign_code_flag_depends_on_regime() -> None:
    text = "The project hosts a JORC Indicated Mineral Resource of 10 Mt at 1.2% Li2O."
    assert profile_of(text, "ca").has(F.FOREIGN_CODE_ESTIMATE, Regime.CA)
    assert not profile_of(text, "au").has(F.FOREIGN_CODE_ESTIMATE)
    ni = "Indicated Mineral Resources prepared under NI 43-101 are 10 Mt at 1.2% Li2O."
    assert profile_of(ni, "au").has(F.FOREIGN_CODE_ESTIMATE, Regime.AU)
    assert not profile_of(ni, "ca").has(F.FOREIGN_CODE_ESTIMATE)


@pytest.mark.parametrize(
    "text",
    [
        "Drilling indicated strong alteration.",
        "The cut-off grade of 0.3 g/t Au was used.",
        "The company appointed a new CFO.",
    ],
)
def test_no_false_assay_flag(text: str) -> None:
    assert not profile_of(text).has(F.ASSAY_RESULTS)


def test_resource_grades_are_not_assay_results() -> None:
    profile = profile_of("Indicated Mineral Resources are 2.0 Mt at 1.1 g/t Au.")
    assert profile.has(F.RESOURCES)
    assert not profile.has(F.ASSAY_RESULTS)


def test_llm_confirmation_can_only_reject() -> None:
    document = parse_text("Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m.")
    context = context_from_answers({"regime": "ca"})
    facts = run_detectors(document)
    rejected = classify(document, facts, context, confirm=lambda flag, _: flag != F.ASSAY_RESULTS)
    assert not rejected.has(F.ASSAY_RESULTS)
    assert set(rejected.flags) < set(classify(document, facts, context).flags)


# --- selector -------------------------------------------------------------------------------

REPO = YamlRulePackRepository()


def selected_ids(text: str, **answers: object) -> set[str]:
    context = context_from_answers({"regime": "ca", **answers})
    document = parse_text(text)
    profile = classify(document, run_detectors(document), context)
    return {s.rule.id for s in select_rules(REPO.list_packs(), profile, context)}


DRILL = "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."


def test_selector_ca_only_selects_ca_and_common_rules() -> None:
    ids = selected_ids(DRILL, regime="ca")
    assert "CA-QP-01" in ids
    assert "GEN-UN-01" in ids
    assert not any(i.startswith("AU-") for i in ids)


def test_selector_au_only_selects_au_and_common_rules() -> None:
    ids = selected_ids(DRILL, regime="au")
    assert {"AU-CP-01", "AU-ER-02", "GEN-UN-01"} <= ids
    assert not any(i.startswith("CA-") for i in ids)


def test_selector_both_regimes() -> None:
    ids = selected_ids(DRILL, regime="both")
    assert {"CA-QP-01", "AU-CP-01", "GEN-UN-01"} <= ids


def test_selector_context_conditions() -> None:
    assert "AU-CP-01" not in selected_ids(DRILL, regime="au", first_disclosure="no")
    assert "AU-ER-02" not in selected_ids(DRILL, regime="au", material_project="no")
    assert "AU-PR-01" in selected_ids(DRILL, regime="au", doc_type="presentation")
    assert "AU-PR-01" not in selected_ids(DRILL, regime="au", doc_type="news_release")


def test_selector_respects_profile() -> None:
    ids = selected_ids("The Company appointed a new CFO.")
    assert "CA-QP-01" not in ids
    assert "CA-LN-02" in ids  # "always" rules apply to every document


def test_selector_skips_not_in_force_packs() -> None:
    ids = {r.id for p in REPO.list_packs() if p.status.value == "not_in_force" for r in p.rules}
    assert not ids & selected_ids(DRILL, regime="both")


# --- questions ------------------------------------------------------------------------------


def test_four_questions() -> None:
    assert [q.id for q in QUESTIONS] == [
        "regime",
        "doc_type",
        "first_disclosure",
        "material_project",
    ]


def test_context_defaults_and_parsing() -> None:
    default = context_from_answers({})
    assert default.regimes == frozenset({Regime.CA})
    assert default.doc_type is DocType.NEWS_RELEASE
    assert default.first_disclosure is True
    assert default.material_project is True
    both = context_from_answers(
        {
            "regime": "BOTH",
            "doc_type": "presentation",
            "first_disclosure": "no",
            "material_project": False,
        }
    )
    assert both.regimes == frozenset({Regime.CA, Regime.AU})
    assert both.doc_type is DocType.PRESENTATION
    assert (both.first_disclosure, both.material_project) == (False, False)


@pytest.mark.parametrize(
    "answers", [{"regime": "us"}, {"first_disclosure": "maybe"}, {"doc_type": "tweet"}]
)
def test_context_rejects_bad_answers(answers: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r".+"):
        context_from_answers(answers)


@pytest.mark.parametrize(
    "text",
    [
        "hi we fing 3kg of gold in a river",
        "We found gold in the creek.",
        "Placer gold claims cover 5 km.",
        "Gold nuggets were collected from the stream.",
    ],
)
def test_informal_finds_are_technical_exploration_info(text: str) -> None:
    profile = profile_of(text)
    assert profile.has(F.SCIENTIFIC_TECHNICAL)
    assert profile.has(F.EXPLORATION_INFO)


@pytest.mark.parametrize(
    "text",
    [
        "Indicated Mineral Resources of 2 Mt at 1 g/t Au for 64,000 oz gold.",
        "The mine will produce 150,000 oz of gold per year.",
    ],
)
def test_metal_quantities_in_estimates_or_rates_are_not_exploration_info(text: str) -> None:
    assert not profile_of(text).has(F.EXPLORATION_INFO)
