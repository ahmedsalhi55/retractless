"""The 4 user questions (spec 2, 7) and the ``CheckContext`` built from the answers."""

from __future__ import annotations

from collections.abc import Mapping

from retractless.domain.document import Frozen
from retractless.domain.profile import Regime
from retractless.domain.rules import DocType


class CheckContext(Frozen):
    regimes: frozenset[Regime]
    doc_type: DocType = DocType.NEWS_RELEASE
    first_disclosure: bool = True
    material_project: bool = True


class Option(Frozen):
    value: str
    label: str


class Question(Frozen):
    id: str
    text: str
    options: list[Option]
    default: str
    help: str = ""


QUESTIONS: list[Question] = [
    Question(
        id="regime",
        text="Which disclosure rules apply?",
        options=[
            Option(value="ca", label="Canada (NI 43-101)"),
            Option(value="au", label="Australia (ASX Listing Rules + JORC 2012)"),
            Option(value="both", label="Both"),
        ],
        default="ca",
    ),
    Question(
        id="doc_type",
        text="What kind of document is this?",
        options=[
            Option(value=DocType.NEWS_RELEASE.value, label="News release / ASX announcement"),
            Option(value=DocType.PRESENTATION.value, label="Investor presentation"),
            Option(value=DocType.WEBSITE.value, label="Website text"),
            Option(value=DocType.OTHER.value, label="Other"),
        ],
        default=DocType.NEWS_RELEASE.value,
    ),
    Question(
        id="first_disclosure",
        text="Is this the first time these results or estimates are disclosed?",
        options=[Option(value="yes", label="Yes"), Option(value="no", label="No")],
        default="yes",
        help="Answer 'No' only if the same results/estimates were already published unchanged.",
    ),
    Question(
        id="material_project",
        text="Is the project material to the company?",
        options=[Option(value="yes", label="Yes"), Option(value="no", label="No")],
        default="yes",
    ),
]

_REGIMES = {
    "ca": frozenset({Regime.CA}),
    "au": frozenset({Regime.AU}),
    "both": frozenset({Regime.CA, Regime.AU}),
}


def _as_bool(value: object, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"yes", "y", "true", "1"}:
        return True
    if text in {"no", "n", "false", "0"}:
        return False
    raise ValueError(f"expected yes/no, got {value!r}")


def regimes_for(value: str) -> frozenset[Regime]:
    try:
        return _REGIMES[value.strip().lower()]
    except KeyError as exc:
        raise ValueError(f"regime must be ca, au or both, got {value!r}") from exc


def context_from_answers(answers: Mapping[str, object]) -> CheckContext:
    """Build the context from question answers; missing answers use the defaults."""
    return CheckContext(
        regimes=regimes_for(str(answers.get("regime") or "ca")),
        doc_type=DocType(str(answers.get("doc_type") or DocType.NEWS_RELEASE.value)),
        first_disclosure=_as_bool(answers.get("first_disclosure"), True),
        material_project=_as_bool(answers.get("material_project"), True),
    )
