"""Generic LLM-backed evaluator (spec 11): one rule per call, structured JSON output, every quote
verified against the document, results cached by document hash + rule + versions + model."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from retractless.application.engine.certainty import demote
from retractless.application.engine.evaluators.base import make_finding, sentence_of
from retractless.application.engine.evidence import find_quote, verify_quotes
from retractless.application.engine.selector import Selected
from retractless.application.ports import (
    LLMCache,
    LLMClient,
    LLMRequest,
    MissingRecordingError,
    RulePackRepository,
)
from retractless.application.questions import CheckContext
from retractless.domain.document import Block, Document
from retractless.domain.facts import Facts
from retractless.domain.findings import AIVerdict, Finding, FindingStatus
from retractless.domain.profile import ContentProfile, FlagEvidence, ProfileFlag
from retractless.domain.rules import Rule

logger = logging.getLogger("retractless.llm")
PROMPT_TEMPLATE_VERSION = "1"
MAX_DOCUMENT_CHARS = 20_000
SYSTEM_PROMPT = (
    "You check ONE disclosure rule against the provided text. You never invent or rewrite text. "
    "Every claim you make must be backed by an exact quote copied character-for-character from "
    'the text. If the text does not allow a confident decision, answer "needs_review". Output '
    "only JSON matching the schema."
)
OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "rule_id": {"type": "string"},
        "status": {"type": "string", "enum": ["pass", "fail", "needs_review", "not_applicable"]},
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"quote": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["quote", "reason"],
                "additionalProperties": False,
            },
        },
        "missing_items": {"type": "array", "items": {"type": "string"}},
        "suggested_fix": {"type": "string"},
        "confidence": {"type": "number"},
    },
    "required": ["rule_id", "status", "evidence", "missing_items", "suggested_fix", "confidence"],
    "additionalProperties": False,
}
FLAG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["confirm", "reject", "unsure"]},
        "quote": {"type": "string"},
    },
    "required": ["decision", "quote"],
    "additionalProperties": False,
}
# --- second opinion on rule-based failures -------------------------------------------------
VERIFY_PROMPT_VERSION = "1"
MAX_VERIFY_CHARS = 600_000  # the whole draft is sent; ~150k tokens at most
VERIFY_SYSTEM_PROMPT = (
    "You review one finding produced by an automated checker for mining disclosure "
    "(Canadian NI 43-101, or ASX Listing Rules Chapter 5 and the JORC Code). The checker reads "
    "text with patterns. It can misread tables, units, names, dates and wording, and it can "
    "treat a passing mention, standard legal text, earlier or planned work, or another "
    "company's data as if it were a disclosure made in this document.\n\n"
    "Decide whether the finding is correct for this document:\n"
    '- "confirmed": the requirement applies to what this document discloses, and the document '
    "really does not meet it.\n"
    '- "refuted": the document meets the requirement somewhere, or the requirement does not '
    "apply to what this document actually discloses.\n"
    '- "unsure": the text does not let you decide.\n\n'
    "Read the whole document, not only the quoted evidence. Decide from the text and the "
    "requirement as stated, not from common practice. Copy every quote character-for-character "
    'from the document. For "refuted", quote the text that meets the requirement or shows that '
    'it does not apply. For "confirmed", quote the text that triggers the requirement. Output '
    "only JSON matching the schema."
)
VERIFY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["confirmed", "refuted", "unsure"]},
        "reason": {"type": "string"},
        "quotes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"quote": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["quote", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["verdict", "reason", "quotes"],
    "additionalProperties": False,
}

BORDERLINE_FLAGS = {
    ProfileFlag.ADJACENT_PROPERTY,
    ProfileFlag.PEER_COMPARISON,
    ProfileFlag.PRODUCTION_TARGET,
    ProfileFlag.FORWARD_LOOKING,
}


class LLMQuote(BaseModel):
    model_config = ConfigDict(extra="ignore")
    quote: str
    reason: str = ""


class VerifyVerdict(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verdict: Literal["confirmed", "refuted", "unsure"]
    reason: str = ""
    quotes: list[LLMQuote] = []


class LLMVerdict(BaseModel):
    model_config = ConfigDict(extra="ignore")
    rule_id: str = ""
    status: Literal["pass", "fail", "needs_review", "not_applicable"]
    evidence: list[LLMQuote] = []
    missing_items: list[str] = []
    suggested_fix: str = ""
    confidence: float = 0.0


def document_hash(document: Document) -> str:
    return hashlib.sha256(document.text.encode("utf-8")).hexdigest()


def cache_key(
    document: Document, rule_id: str, pack_version: str, prompt_version: str, model_id: str
) -> str:
    """Spec 11.3: sha256(document_text) + rule_id + pack_version + prompt_version + model_id."""
    parts = [document_hash(document), rule_id, pack_version, prompt_version, model_id]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _excerpt_blocks(document: Document, selected: Selected) -> list[Block]:
    if len(document.text) <= MAX_DOCUMENT_CHARS:
        return list(document.blocks)
    wanted: set[int] = set()
    for span in selected.trigger_spans:
        block = document.block_at(span.start)
        if block is not None:
            index = document.block_index(block.id)
            wanted |= {index - 1, index, index + 1}
    picked = [document.blocks[i] for i in sorted(wanted) if 0 <= i < len(document.blocks)]
    budget, chosen = MAX_DOCUMENT_CHARS, []
    for block in picked:
        if budget - len(block.text) < 0:
            break
        chosen.append(block)
        budget -= len(block.text)
    return chosen


def _facts_summary(facts: Facts) -> str:
    groups = {
        "grade intervals": [g.text for g in facts.grade_intervals],
        "resource figures": [r.text for r in facts.resource_figures],
        "QP/CP mentions": [q.text for q in facts.qp_mentions],
        "laboratories": [lab.text for lab in facts.lab_mentions],
        "studies": [s.text for s in facts.study_mentions],
        "codes": [c.text for c in facts.code_mentions],
    }
    lines = [f"- {name}: {', '.join(items[:8])}" for name, items in groups.items() if items]
    return "\n".join(lines) or "- (none detected)"


class LLMEvaluator:
    """Implements ``LLMRuleEvaluator`` for the ``CheckDocument`` use case."""

    def __init__(
        self,
        client: LLMClient,
        rulepacks: RulePackRepository,
        cache: LLMCache,
        confirm_flags: bool = False,
        *,
        verify_failures: bool = True,
        judgments: bool = True,
    ) -> None:
        self._client = client
        self._rulepacks = rulepacks
        self._cache = cache
        self._confirm_flags = confirm_flags
        self._verify_failures = verify_failures
        self._judgments = judgments

    @property
    def runs_judgments(self) -> bool:
        """False: judgment-only rules are left for a person (only failures are verified)."""
        return self._judgments

    # --- prompt -----------------------------------------------------------------------------

    def _rule_prompt(self, rule: Rule) -> str:
        if not rule.check.llm_prompt:
            return ""
        return self._rulepacks.read_prompt(rule.pack_id, rule.check.llm_prompt)

    def prompt_version(self, rule: Rule) -> str:
        material = "\n".join(
            [
                PROMPT_TEMPLATE_VERSION,
                SYSTEM_PROMPT,
                json.dumps(OUTPUT_SCHEMA),
                rule.requirement or rule.message,
                *rule.required_items,
                self._rule_prompt(rule),
            ]
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]

    def build_user_prompt(
        self, selected: Selected, document: Document, facts: Facts, context: CheckContext
    ) -> str:
        rule = selected.rule
        items = "\n".join(f"- {item}" for item in rule.required_items) or "- (see requirement)"
        excerpt = "\n\n".join(f"[{b.id}] {b.text}" for b in _excerpt_blocks(document, selected))
        extra = self._rule_prompt(rule)
        return (
            f"RULE {rule.id}: {rule.title}\nSource: {rule.source_ref}\n\n"
            f"Plain-language requirement:\n{rule.requirement or rule.message}\n\n"
            f"Required items:\n{items}\n\n"
            + (f"Rule-specific guidance:\n{extra}\n\n" if extra else "")
            + f"Document type: {context.doc_type.value}. First disclosure: "
            f"{context.first_disclosure}. Material project: {context.material_project}.\n\n"
            f"Detector facts:\n{_facts_summary(facts)}\n\n"
            f"Document excerpt(s) (block IDs in brackets):\n<document>\n{excerpt}\n</document>\n\n"
            f"Return JSON with rule_id \"{rule.id}\". For 'fail', quote the sentence that triggers "
            "the requirement and list missing_items."
        )

    # --- call -------------------------------------------------------------------------------

    def _pack_version(self, rule: Rule) -> str:
        return self._rulepacks.get_pack(rule.pack_id).version

    def _call(
        self,
        rule: Rule,
        user: str,
        key: str,
        schema: dict[str, Any],
        *,
        system: str = SYSTEM_PROMPT,
        document: str | None = None,
    ) -> dict[str, Any]:
        cached = self._cache.get(key)
        hit = cached is not None
        started = time.perf_counter()
        if cached is None:
            cached = self._client.complete_json(
                LLMRequest(
                    system=system,
                    user=user,
                    json_schema=schema,
                    rule_id=rule.id,
                    cache_key=key,
                    document=document,
                )
            )
            self._cache.put(key, cached)
        logger.info(
            "llm_call",
            extra={
                "rule_id": rule.id,
                "model_id": self._client.model_id,
                "cache_hit": hit,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return cached

    def evaluate(
        self,
        selected: Selected,
        document: Document,
        facts: Facts,
        profile: ContentProfile,
        context: CheckContext,
    ) -> Finding:
        rule = selected.rule
        key = cache_key(
            document,
            rule.id,
            self._pack_version(rule),
            self.prompt_version(rule),
            self._client.model_id,
        )
        try:
            raw = self._call(
                rule, self.build_user_prompt(selected, document, facts, context), key, OUTPUT_SCHEMA
            )
            verdict = LLMVerdict.model_validate(raw)
        except ValidationError:
            return self._review(
                selected, document, "The AI answer was not valid JSON for the schema."
            )
        except MissingRecordingError:
            raise
        except Exception as exc:  # provider errors and refusals become needs_review
            logger.warning(
                "llm_error", extra={"rule_id": rule.id, "error_type": type(exc).__name__}
            )
            return self._review(
                selected, document, f"The AI check could not run ({type(exc).__name__})."
            )
        return self._to_finding(selected, document, verdict)

    def _review(self, selected: Selected, document: Document, note: str) -> Finding:
        spans = [sentence_of(document, s) for s in selected.trigger_spans[:2]]
        finding = make_finding(
            selected.rule, FindingStatus.NEEDS_REVIEW, document, spans, notes=[note]
        )
        return finding.model_copy(update={"decided_by": "ai"})

    def _to_finding(self, selected: Selected, document: Document, verdict: LLMVerdict) -> Finding:
        """Spec 11.3: discard unverifiable quotes; a 'fail' without a valid quote becomes
        'needs_review'."""
        rule = selected.rule
        verified = verify_quotes(document, [(q.quote, q.reason) for q in verdict.evidence])
        status = FindingStatus(verdict.status)
        notes = [f"AI check (confidence {verdict.confidence:.2f})."]
        if verified.discarded:
            notes.append(
                f"{verified.discarded} AI quote(s) were not found in the text and were discarded."
            )
        if status is FindingStatus.FAIL and not verified.spans:
            status = FindingStatus.NEEDS_REVIEW
            notes.append("The AI reported a problem but gave no verifiable quote.")
        if verdict.suggested_fix and status is FindingStatus.FAIL:
            notes.append(
                "AI suggestion (check against the official text before use): "
                + verdict.suggested_fix
            )
        spans = [span for span, _ in verified.spans]
        if not spans and status is FindingStatus.NEEDS_REVIEW:
            spans = [sentence_of(document, s) for s in selected.trigger_spans[:2]]
        finding = make_finding(
            rule, status, document, spans, missing=verdict.missing_items, notes=notes
        )
        return finding.model_copy(update={"decided_by": "ai"})

    # --- second opinion on a rule-based failure ----------------------------------------------

    def verify_failure(
        self,
        selected: Selected,
        finding: Finding,
        document: Document,
        facts: Facts,
        context: CheckContext,
    ) -> Finding:
        """Ask the model whether a rule-based ``fail`` is right. It stays ``fail`` only if the
        model confirms it with a quote found in the text. A refutation needs a verified quote
        too, and moves the finding to ``needs_review`` (never to ``pass``, spec 11.3)."""
        if not self._verify_failures or finding.status is not FindingStatus.FAIL:
            return finding
        if len(document.text) > MAX_VERIFY_CHARS:
            return _noted(finding, "The draft is too long for the AI check; not verified.", "error")
        rule = selected.rule
        user = self._verify_prompt(rule, finding, context)
        signature = json.dumps(
            [finding.missing_items, [e.quote for e in finding.evidence]], sort_keys=True
        )
        key = hashlib.sha256(
            "|".join(
                [
                    document_hash(document),
                    "verify",
                    rule.id,
                    self._pack_version(rule),
                    VERIFY_PROMPT_VERSION,
                    hashlib.sha256(VERIFY_SYSTEM_PROMPT.encode()).hexdigest()[:12],
                    self._client.model_id,
                    signature,
                ]
            ).encode()
        ).hexdigest()
        try:
            raw = self._call(
                rule,
                user,
                key,
                VERIFY_SCHEMA,
                system=VERIFY_SYSTEM_PROMPT,
                document=f"<document>\n{document.text}\n</document>",
            )
            answer = VerifyVerdict.model_validate(raw)
        except MissingRecordingError:
            raise
        except Exception as exc:  # provider errors and refusals: keep the rule-based result
            logger.warning(
                "llm_verify_error", extra={"rule_id": rule.id, "error_type": type(exc).__name__}
            )
            return _noted(finding, f"The AI check could not run ({type(exc).__name__}).", "error")
        verified = verify_quotes(document, [(q.quote, q.reason) for q in answer.quotes])
        spans = [span for span, _ in verified.spans]
        reason = answer.reason.strip()
        if answer.verdict == "confirmed":
            return _noted(finding, f"AI check agreed: {reason}", "confirmed")
        if answer.verdict == "refuted" and spans:
            refuted = demote(finding, document, f"AI check disagreed: {reason}", spans)
            return refuted.model_copy(update={"ai_verdict": "refuted"})
        if answer.verdict == "refuted":
            return _noted(
                finding,
                f"AI check disagreed but gave no quote found in the text: {reason}",
                "unsure",
            )
        unsure = demote(finding, document, f"AI check could not confirm this: {reason}", spans)
        return unsure.model_copy(update={"ai_verdict": "unsure"})

    def _verify_prompt(self, rule: Rule, finding: Finding, context: CheckContext) -> str:
        items = "\n".join(f"- {item}" for item in rule.required_items) or "- (see requirement)"
        missing = "\n".join(f"- {m}" for m in finding.missing_items) or "- (none listed)"
        quoted = "\n".join(f'- "{e.quote}"' for e in finding.evidence) or "- (none)"
        return (
            f"RULE {rule.id}: {rule.title}\nSource: {rule.source_ref}\n\n"
            f"Requirement:\n{rule.requirement or rule.message}\n\n"
            f"Required items:\n{items}\n\n"
            f"Document type: {context.doc_type.value}. First disclosure: "
            f"{context.first_disclosure}. Material project: {context.material_project}.\n\n"
            f"The checker's finding: {finding.message}\n"
            f"Items it says are missing:\n{missing}\n"
            f"Text it pointed at:\n{quoted}\n\n"
            "Is this finding correct for the document above?"
        )

    # --- profile confirmation ---------------------------------------------------------------

    def confirm_flag(self, document: Document, flag: ProfileFlag, evidence: FlagEvidence) -> bool:
        """The LLM may only reject a borderline flag, with a verified quote (spec 10)."""
        if not self._confirm_flags or flag not in BORDERLINE_FLAGS:
            return True
        quotes = [document.quote(s) for s in evidence.spans[:5]]
        user = (
            f"Does this document really contain '{flag.value.replace('_', ' ')}' content? "
            f"Detector hits: {quotes}\n<document>\n{document.text[:MAX_DOCUMENT_CHARS]}\n"
            "</document>\nAnswer 'reject' only if the hits are clearly not this kind of "
            "content, and quote the text that shows it."
        )
        rule_stub = Rule.model_validate(
            {
                "id": "GEN-PF-00",
                "title": "profile flag confirmation",
                "source_ref": "-",
                "source_id": "-",
                "severity": "check",
                "message": "flag confirmation",
                "applies_when": {"regime": ["CA"]},
                "check": {"kind": "llm"},
            }
        )
        key = hashlib.sha256(
            f"{document_hash(document)}|flag|{flag.value}|{self._client.model_id}".encode()
        ).hexdigest()
        try:
            answer = self._call(rule_stub, user, key, FLAG_SCHEMA)
        except Exception:
            return True
        if answer.get("decision") != "reject":
            return True
        return find_quote(document, str(answer.get("quote", ""))) is None


def _noted(finding: Finding, note: str, verdict: AIVerdict) -> Finding:
    return finding.model_copy(update={"notes": [*finding.notes, note], "ai_verdict": verdict})
