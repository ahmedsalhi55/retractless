"""Findings and the aggregated report (spec 6.3, 13). Advisory only: never says "compliant"."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from retractless.domain.document import Frozen


class FindingStatus(StrEnum):
    FAIL = "fail"
    NEEDS_REVIEW = "needs_review"
    PASS = "pass"
    NA = "not_applicable"


STATUS_ORDER: dict[FindingStatus, int] = {
    FindingStatus.FAIL: 0,
    FindingStatus.NEEDS_REVIEW: 1,
    FindingStatus.PASS: 2,
    FindingStatus.NA: 3,
}


class Category(StrEnum):
    """Where a finding sits in the checklist the user works through (checklist mode):

    - ``problem``: a likely problem - a check proven reliable on real releases, or one the AI
      second check confirmed with a quote, or an AI judgment backed by a quote.
    - ``confirm``: a rule-based check could not find something, or found something it is not
      sure about: the user confirms.
    - ``read``: a judgment check that needs a reader (no AI, or the AI could not decide).
    - ``found``: the requirement is addressed; the evidence shows where.
    """

    PROBLEM = "problem"
    CONFIRM = "confirm"
    READ = "read"
    FOUND = "found"
    NA = "not_applicable"


CATEGORY_ORDER: dict[Category, int] = {
    Category.PROBLEM: 0,
    Category.CONFIRM: 1,
    Category.READ: 2,
    Category.FOUND: 3,
    Category.NA: 4,
}
CATEGORY_LABEL: dict[Category, str] = {
    Category.PROBLEM: "Likely problems",
    Category.CONFIRM: "To confirm",
    Category.READ: "To read",
    Category.FOUND: "Found",
    Category.NA: "Not applicable",
}
DecidedBy = Literal["rules", "ai", "nobody"]
AIVerdict = Literal["confirmed", "refuted", "unsure", "error"]


class Evidence(Frozen):
    quote: str
    start: int
    end: int
    note: str | None = None


class Finding(Frozen):
    rule_id: str
    status: FindingStatus
    severity: str  # Severity value; kept as str to avoid a findings -> rules import cycle
    message: str
    fix: str | None = None
    evidence: list[Evidence] = []
    missing_items: list[str] = []
    source_ref: str = ""
    title: str = ""
    source_url: str | None = None
    check_kind: str = ""
    notes: list[str] = []
    decided_by: DecidedBy = "rules"  # "nobody": a judgment check that was not run
    ai_verdict: AIVerdict | None = None  # the AI second check on a rule-based failure

    @property
    def category(self) -> Category:
        if self.status is FindingStatus.FAIL:
            return Category.PROBLEM
        if self.status is FindingStatus.PASS:
            return Category.FOUND
        if self.status is FindingStatus.NA:
            return Category.NA
        return Category.CONFIRM if self.decided_by == "rules" else Category.READ


FOOTER = (
    "Retractless is a pre-check tool, not legal or professional advice. "
    "A qualified person and legal counsel must review all disclosure."
)


class Report(Frozen):
    findings: list[Finding]
    checks_applied: int
    counts_by_status: dict[str, int]
    counts_by_severity: dict[str, int]
    counts_by_category: dict[str, int] = {}
    summary: str
    footer: str = FOOTER
    regimes: list[str] = []
    pack_versions: dict[str, str] = {}
    profile_flags: list[str] = []
    generated_at: str = ""
