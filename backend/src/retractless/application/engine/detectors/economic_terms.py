"""Detector ``economic_terms``: NPV, IRR, payback, after-tax, pre-tax, capex, opex, AISC, cash flow,
LOM, mine life, production rate."""

from __future__ import annotations

from retractless.application.engine.detectors.common import phrases
from retractless.domain.document import Document
from retractless.domain.facts import EconomicTerm

TERMS = {
    "npv": r"\bNPV(?:\s?\d{1,2}\s?%?)?\b|net\s+present\s+value",
    "irr": r"\bIRR\b|internal\s+rate\s+of\s+return",
    "payback": r"\bpayback(?:\s+period)?\b",
    "after_tax": r"\bafter[- ]tax\b|post[- ]tax",
    "pre_tax": r"\bpre[- ]tax\b|before[- ]tax",
    "capex": r"\bcapex\b|capital\s+costs?|initial\s+capital|pre-?production\s+capital|"
    r"sustaining\s+capital|capital\s+expenditures?",
    "opex": r"\bopex\b|operating\s+costs?",
    "aisc": r"\bAISC\b|all[- ]in\s+sustaining\s+costs?",
    "cash_flow": r"\b(?:free\s+)?cash\s+flows?\b",
    "lom": r"\bLOM\b|life[- ]of[- ]mine",
    "mine_life": r"\bmine\s+life\b",
    "production_rate": r"production\s+rate|(?:average\s+)?annual\s+production|\bMtpa\b|\bktpa\b|"
    r"tonnes\s+per\s+(?:day|annum|year)|\btpd\b|throughput",
    "revenue": r"\brevenues?\b",
    "ebitda": r"\bEBITDA\b",
}


def detect(document: Document) -> list[EconomicTerm]:
    return [
        EconomicTerm(span=p.span, text=p.text, term=p.term)
        for p in phrases(document, "economic", TERMS)
    ]
