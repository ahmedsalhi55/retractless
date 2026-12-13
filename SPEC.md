# RETRACTLESS — Build Prompt / Spec

> **How to use this file**
> 1. Create an empty repo. Save this file at the root as `SPEC.md`.
> 2. Open it with your AI coding tool (Claude Code, Cursor, etc.) and say:
>    *"Read SPEC.md fully. Build milestone M0 only. Run the tests. Stop and show me the results."*
> 3. Do one milestone per session. Never ask the AI to "build everything".
>
> **Research date:** 12 December 2026. Rules below are summarized in plain words from the official
> sources listed in section 18. Before selling this product, have a **qualified person (geologist)
> and a securities lawyer** review the rule catalog (section 12). Exact cautionary wordings must be
> copied from the official texts, never typed from memory.

---

## 1. Your role (instructions for the AI coding assistant)

You are a senior software engineer building **Retractless**, a tool that checks a mining company's
**draft** public disclosure (news release, investor presentation, website text) **before it is
published**, and flags lines that may break Canadian (NI 43-101) or Australian (ASX Listing Rules
Chapter 5 + JORC Code 2012) mining disclosure rules.

Hard rules for you, the AI:
- **Never invent a rule, a section number, or regulatory wording.** Only implement rules listed in
  section 12. If a check needs exact official wording that is not in this file, write a `TODO`
  with the source URL and ask the human.
- Work **one milestone at a time** (section 15). Before coding, restate the milestone plan in at most
  5 bullets. After coding, run all tests and show the output.
- Follow the architecture in section 5 exactly. Domain code must never import infrastructure code.
- Every check you implement must have passing **and** failing test fixtures.
- If something is ambiguous, ask instead of guessing.

---

## 2. The product in one paragraph

A user pastes or uploads a draft disclosure, answers 4 quick questions (regime, document type, is
this the first time these results/estimates are disclosed, is the project material to the company),
and gets a report: each problem is shown with the **exact sentence** that triggered it, the **rule**
it may break (with section number and link), a **plain-language explanation**, and a **suggested
fix**. The tool never publishes or edits anything by itself. The qualified person (QP) / competent
person (CP) and the company's lawyers make the final decision.

---

## 3. Non-negotiable principles

1. **Advisory only.** The tool must never say a document is "compliant". The best possible result
   text is: *"No issues found by the N checks that applied. This is not a compliance opinion. Your
   qualified person and legal counsel must review this disclosure."*
2. **Evidence or nothing.** Every finding must point to an exact text span in the document (start/end
   character offsets). For "missing item" findings, the evidence is the sentence that triggered the
   requirement (e.g., the assay result that requires a lab name).
3. **Deterministic first, AI second.** Use code (regex/parsers/arithmetic) wherever possible. Use the
   LLM only for judgment checks (e.g., "is this an economic analysis?"). The LLM's quotes are verified
   against the document text; unverifiable quotes are discarded.
4. **Rules are data, not code.** Each rule lives in a YAML file inside a versioned **rule pack**.
   Changing a rule must not require changing engine code (unless a new evaluator type is needed).
5. **Drafts are confidential.** A draft release about drill results is **material non-public
   information**. Default behaviour: nothing is stored, nothing is logged except metadata, uploads
   are deleted after the check, LLM calls use a provider/config with no training and minimal
   retention. Offer a self-hosted/local-model mode later (M9).
6. **Honest uncertainty.** When the tool cannot decide (e.g., prominence cannot be judged from plain
   text), it returns `needs_review`, not `pass`.

---

## 4. Regulatory scope and versions (as of 12 Dec 2026 — re-check before launch)

| Regime | Rule pack ID | Status |
|---|---|---|
| Canada — NI 43-101 + Companion Policy 43-101CP (consolidation with amendments effective 9 June 2023) + NI 51-102 Part 4A for forward-looking info | `ca-ni43101-2016` | **In force.** |
| Canada — proposed repeal & replacement of NI 43-101 (CSA notice 12 June 2025; comments closed 10 Oct 2025) | `ca-ni43101-proposed-2025` | **Not in force** as of late 2026. Build only a stub + section-number mapping table (M10). New draft renumbers sections (e.g., s.10 name of QP, s.11 data verification, s.12 exploration information, s.13 resources/reserves, s.7 restricted disclosure, s.8 historical estimates, s.9 limitation on disclaimers). |
| Australia — ASX Listing Rules 5.6–5.24 + JORC Code 2012 (Appendix 5A) + ASX Guidance Note 31 + ASX compliance updates 04/23, 08/24, 01/25 | `au-asx-ch5-jorc2012` | **In force** (JORC 2012 mandatory since 1 Dec 2013). |
| Australia — new JORC Code | `au-asx-ch5-jorc2026` | Being finalised (JORC targeted Q3–Q4 2026, then ASX consultation and a transition period). Stub only. |
| Both | `common-integrity` | Arithmetic, units and consistency checks (not regulations; quality checks). |

Out of scope for v1: US SEC S-K 1300, technical reports themselves (Form 43-101F1), MD&A/AIF
specifics, oral statements, social media monitoring.

---

## 5. Architecture (clean architecture)

### 5.1 Layers and dependency rule
```
interface  ──▶  application  ──▶  domain
    │               │                ▲
    └──────▶  infrastructure ────────┘   (infrastructure implements ports defined in application)
```
- **domain**: pure Python. Entities, value objects, rule model, finding model. No I/O, no frameworks.
- **application**: use cases (`CheckDocument`, `ListRulePacks`, `ExplainRule`) and **ports**
  (abstract interfaces: `DocumentParser`, `LLMClient`, `RulePackRepository`, `ReportRenderer`, `Clock`).
- **engine**: (part of application) detectors, classifier, rule selector, evaluators, evidence verifier.
  Deterministic evaluators are pure functions.
- **infrastructure**: adapters — file parsers, LLM providers, YAML rule loader, renderers.
- **interface**: FastAPI REST API, CLI, Next.js web UI.

### 5.2 Tech stack
- Backend: **Python 3.12, FastAPI, Pydantic v2**, PyYAML + `jsonschema`, `python-docx`,
  `pdfplumber` (MIT license; gives font size/name per character), `python-pptx` (v2), `pytest`,
  `ruff`, `mypy --strict`.
- Frontend: **Next.js (TypeScript strict) + Tailwind**.
- LLM: provider-agnostic `LLMClient` port; adapters for at least one provider; JSON-schema
  structured output; temperature 0.
- CI: GitHub Actions running lint, types, unit tests, rule-fixture tests, eval summary.

### 5.3 Folder tree
```
retractless/
  SPEC.md
  backend/
    pyproject.toml
    src/retractless/
      domain/
        document.py        # Document, Block, Span, Style
        facts.py           # Fact types (see 6.2)
        profile.py         # ContentProfile flags (see 10)
        rules.py           # Rule, RulePack, Applicability, Severity, CheckKind
        findings.py        # Finding, FindingStatus, Evidence
      application/
        ports.py           # DocumentParser, LLMClient, RulePackRepository, ReportRenderer, Clock
        check_document.py  # main use case
        questions.py       # the 4 user questions -> CheckContext
        engine/
          detectors/       # one module per detector (deterministic)
          classifier.py    # builds ContentProfile from facts (+ optional LLM confirm)
          selector.py      # picks applicable rules
          evaluators/      # deterministic evaluators keyed by name
          llm_evaluator.py # generic LLM-backed evaluator
          prominence.py    # style/proximity comparisons
          evidence.py      # quote verification + span mapping
          arithmetic.py    # tonnage x grade -> contained metal checks
      infrastructure/
        parsers/ text.py docx.py pdf.py pptx.py
        llm/ base.py <provider>.py cache.py
        rulepacks/ yaml_repository.py schema.json
        render/ html.py pdf.py json.py
      interface/
        api.py             # FastAPI
        cli.py             # `retractless check <file> --regime ca|au|both`
    rulepacks/
      ca-ni43101-2016/pack.yaml + rules/*.yaml + prompts/*.md
      au-asx-ch5-jorc2012/...
      common-integrity/...
      ca-ni43101-proposed-2025/ (stub)  au-asx-ch5-jorc2026/ (stub)
    tests/
      unit/                # detectors, evaluators, parsers, arithmetic
      rules/               # auto-generated from YAML fixtures (pass/fail)
      golden/              # real-world cases + expected rule hits
      eval/                # recall/precision report script
  frontend/
    app/ (upload/paste page, questions, results page, export)
```

---

## 6. Domain model (sketch — implement with Pydantic v2, frozen models)

### 6.1 Document
```python
class Style(BaseModel):  # may be None for plain text
    font_name: str | None; font_size: float | None
    bold: bool | None; italic: bool | None; color: str | None
    heading_level: int | None   # 0 = body, 1..6 = heading
    page: int | None

class Block(BaseModel):
    id: str; kind: Literal["heading","paragraph","table","list_item","caption","footnote"]
    text: str; start: int; end: int          # offsets into Document.text
    style: Style | None
    table: list[list[str]] | None            # for tables

class Document(BaseModel):
    text: str                                # full normalized text
    blocks: list[Block]
    source_format: Literal["text","docx","pdf","pptx","html"]
    has_style_info: bool                     # False for pasted text
```

### 6.2 Facts (produced by detectors; each fact has a `span`)
`GradeInterval` (value, unit, element, width, width_unit, is_true_width: bool|None, hole_id|None),
`MetalEquivalent` (label like AuEq/CuEq, value, unit), `ResourceFigure` (category, tonnes, grade,
contained, units), `QPMention` (name, designation, relationship text), `LabMention` (name,
location|None), `MoneyFigure` (amount, currency, context), `EconomicTerm` (NPV, IRR, payback, capex,
opex, AISC, cash flow, mine life, production rate), `StudyMention` (PEA, scoping, PFS, FS),
`CodeMention` (NI 43-101, JORC, SAMREC, S-K 1300…), `DateMention` (effective date…),
`DrillTableColumns` (which columns exist), `Phrase` (promotional/term-of-art hits).

### 6.3 Rules and findings
```python
class Severity(str, Enum): MUST = "must_fix"; SHOULD = "should_fix"; CHECK = "check"
class CheckKind(str, Enum): DET="deterministic"; LLM="llm"; HYB="hybrid"; STYLE="style"
class FindingStatus(str, Enum): FAIL="fail"; NEEDS_REVIEW="needs_review"; PASS="pass"; NA="not_applicable"

class Evidence(BaseModel): quote: str; start: int; end: int; note: str | None

class Finding(BaseModel):
    rule_id: str; status: FindingStatus; severity: Severity
    message: str; fix: str | None
    evidence: list[Evidence]; missing_items: list[str] = []
    source_ref: str            # e.g. "NI 43-101 s.3.3(2)(f)"
```

---

## 7. Pipeline (`CheckDocument` use case)

1. **Parse** → `Document` (keep char offsets; keep styles when available).
2. **Context** from the 4 user questions: `regime` (CA / AU / both), `doc_type` (news release /
   presentation / website text / other), `first_disclosure` (bool, default true),
   `material_project` (bool, default true).
3. **Detect** → `Facts` (deterministic, section 9).
4. **Classify** → `ContentProfile` flags with evidence (section 10). Deterministic signals first;
   optional LLM confirmation for borderline flags.
5. **Select** rules whose `applies_when` matches the profile + context + regime.
6. **Evaluate** each rule (deterministic evaluator, LLM evaluator, or both).
7. **Verify evidence** (section 11.3). Drop or downgrade unverifiable findings.
8. **Aggregate** → report: counts by status/severity; findings sorted MUST → SHOULD → CHECK.
9. **Render** HTML/JSON/PDF. Delete the upload.

Each step is a separate, unit-tested function.

---

## 8. Rule pack format

`pack.yaml`
```yaml
id: ca-ni43101-2016
regime: CA
title: "NI 43-101 (in force) + 43-101CP + NI 51-102 Part 4A"
version: 1.0.0
status: in_force
sources:
  - id: NI43101
    title: "NI 43-101 unofficial consolidation (amendments effective 9 June 2023)"
    url: https://osc.ca/sites/default/files/2024-04/ni_20230609_43-101_unofficial-consolidation.pdf
```
`rules/CA-QP-01.yaml`
```yaml
id: CA-QP-01
title: Name the qualified person and their relationship to the issuer
source_ref: "NI 43-101 s.3.1"
source_id: NI43101
severity: must_fix
applies_when:
  regime: [CA]
  profile_any: [scientific_technical]
check:
  kind: hybrid
  evaluator: qp_named_with_relationship     # deterministic first
  llm_prompt: prompts/CA-QP-01.md            # used only if deterministic result is inconclusive
message: "The release gives technical information but does not clearly name the qualified person and/or their relationship to the company."
fix: "Add a QP statement: name, professional designation, title, whether they are independent of or employed by the company, and that they reviewed/approved the technical information."
why_it_matters: "CSA Staff Notice 43-309: 58% of 130 reviewed investor presentations failed to name the QP and relationship."
fixtures:
  fail:
    - "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."
  pass:
    - "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m. The technical content of this release was reviewed and approved by Jane Doe, P.Geo., VP Exploration and an employee of the Company, a qualified person under NI 43-101."
```
A JSON Schema (`schema.json`) validates every rule file in CI. Minimum 3 `fail` + 3 `pass`
fixtures per rule before the rule is enabled (`enabled: false` until then).

---

## 9. Detectors (deterministic, each with unit tests)

| Detector | Examples it must catch |
|---|---|
| `grade_interval` | `12.4 g/t Au over 3.0 m`, `3.0 m @ 12.4 g/t Au`, `1.25% Cu across 10.5 metres`, `0.35 oz/t Au over 5 ft`, `2,450 ppm Li2O over 14 m`; flags `true width` / `core length` / `down hole` / `downhole` wording |
| `metal_equivalent` | `AuEq`, `CuEq`, `AgEq`, `ZnEq`, `Li2O eq`, `gold equivalent`, `copper-equivalent` |
| `resource_figure` | `Indicated Mineral Resource of 2.1 Mt at 5.4 g/t Au for 365,000 oz`; categories Measured/Indicated/Inferred, Proven/Proved/Probable; "M&I", "MI&I" |
| `qp_cp_mention` | `qualified person`, `QP`, `competent person`, `P.Geo.`, `P.Eng.`, `géo.`, `ing.`, `MAusIMM`, `MAIG`, `FAusIMM` + nearby person name |
| `lab_mention` | `ALS`, `SGS`, `Bureau Veritas`, `Actlabs`, `MSALabs`, `Intertek`, `AGAT` + location words |
| `money_figure` | `$1.2 billion`, `US$450M`, `C$`, `A$`, with nearby `in-situ`, `in the ground`, `gross value` |
| `economic_terms` | NPV, IRR, payback, after-tax, pre-tax, capex, capital cost, opex, AISC, cash flow, LOM, mine life, production rate |
| `study_mentions` | PEA, preliminary economic assessment, scoping study, pre-feasibility, PFS, feasibility study, FS, production decision |
| `code_mentions` | NI 43-101, JORC, SAMREC, S-K 1300, PERC, "historical", "historic", "non-compliant", "not NI 43-101 compliant" |
| `exploration_target` | "exploration target", "target of X to Y Mt", "potential of", ranges `X–Y Mt at A–B g/t` |
| `visual_estimate` | "visual estimate", "visible", "% sulphides", "% chalcopyrite", "spodumene observed", photo captions of core |
| `drill_table` | detect tables and map columns to: hole ID, easting, northing, RL/elevation, dip, azimuth, from, to, width/interval, depth, end of hole |
| `forward_looking` | will, expects, anticipates, plans, intends, targets, estimates, forecast, "forward-looking" |
| `adjacent_property` | adjacent, neighbouring/neighboring, nearby, along strike, contiguous, "next to <other company>" |
| `peer_comparison` | "compared to", "similar to", "peers", tables listing other companies' deposits |
| `promotional_terms` | world-class, spectacular, exceptional, bonanza, production ready, game-changing, management estimate, "ore" (context-checked), single digit / double digit (AU) |
| `units` | g/t, gpt, ppm, ppb, %, oz/t, opt, lb, Mt, kt, t, oz, Moz, koz, m, ft |

---

## 10. Content profile flags

`scientific_technical`, `exploration_info`, `assay_results`, `drilling_results`, `resources`,
`reserves`, `economic_analysis`, `pea`, `scoping_study`, `pfs_fs_terms`, `production_decision`,
`exploration_target`, `historical_estimate`, `foreign_code_estimate`, `metal_equivalent`,
`visual_estimate`, `production_target`, `forecast_financials`, `adjacent_property`,
`peer_comparison`, `forward_looking`, `technical_report_filed`, `streamlined_cp_statement`,
`headline_present`.
Each flag stores the evidence spans that set it. Flags come from detectors; the LLM may only
**confirm or reject** a flag with a verified quote, never add one without evidence.

---

## 11. LLM contract

### 11.1 Prompt template (one rule per call, or a small group of related rules)
System:
> You check ONE disclosure rule against the provided text. You never invent or rewrite text.
> Every claim you make must be backed by an exact quote copied character-for-character from the
> text. If the text does not allow a confident decision, answer "needs_review". Output only JSON
> matching the schema.

User: rule title, plain-language requirement, list of required items, the relevant document
excerpt(s) (with block IDs), and the detector facts.

### 11.2 Output schema
```json
{ "rule_id": "string",
  "status": "pass | fail | needs_review | not_applicable",
  "evidence": [{ "quote": "exact text", "reason": "string" }],
  "missing_items": ["string"],
  "suggested_fix": "string",
  "confidence": 0.0 }
```

### 11.3 Evidence verification (mandatory)
- Normalize whitespace/quotes, then find each `quote` in `Document.text`. Not found → discard it.
- `fail` with zero valid quotes → downgrade to `needs_review`.
- If a deterministic evaluator says FAIL and the LLM says PASS → `needs_review` (never silently pass).
- Cache key: `sha256(document_text) + rule_id + pack_version + prompt_version + model_id`.
- Temperature 0. Log only rule IDs, statuses, timings — **never document text**.

### 11.4 Prominence / proximity evaluator (`STYLE` checks)
- Proximity: cautionary statement in the **same block** or the **immediately preceding/following
  block**, on the **same page**.
- Equal prominence: same font size (±0.5 pt), same emphasis (bold/italic/colour) and same heading
  level as the statement it qualifies. If the qualified statement is a heading, the caution must
  also be a heading.
- If `Document.has_style_info` is false → `needs_review` with message "Paste/upload the original
  .docx or .pdf to check prominence."

---

## 12. Rule catalog

Legend — **Sev**: MUST = explicit rule; SHOULD = regulator guidance/expectation; CHECK = reminder or
judgment the user must confirm. **Kind**: DET deterministic, LLM, HYB both, STYLE formatting.
"Applies when" uses profile flags (section 10) and context (section 7).

### 12.1 Canada — `ca-ni43101-2016`

**Qualified person & data verification**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-QP-01 | The QP who prepared, supervised or approved the technical info is named, with their relationship to the issuer | scientific_technical | NI 43-101 s.3.1 | MUST | HYB |
| CA-QP-02 | The QP statement makes clear the QP prepared, supervised or approved the information (s.2.1 requires the disclosure to be based on such information) | scientific_technical | s.2.1 | SHOULD | HYB |
| CA-DV-01 | States whether a QP verified the data, how, and any limitations; if not verified, explains why | scientific_technical | s.3.2 | MUST | LLM |

**Exploration information & sample results**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-EX-01 | Summary of material results, interpretation, and QA/QC measures | exploration_info | s.3.3(1)(a)–(c) | MUST | LLM |
| CA-EX-02 | Location and type of samples | assay_results | s.3.3(2)(a) | MUST | HYB |
| CA-EX-03 | For drilling: hole location, azimuth, dip, and depth of sampled intervals | drilling_results | s.3.3(2)(b) | MUST | HYB (drill_table) |
| CA-EX-04 | Analytical values and widths, and true widths to the extent known (if unknown, say so) | assay_results | s.3.3(2)(c) | MUST | HYB |
| CA-EX-05 | Significantly higher-grade intervals inside a lower-grade intersection are disclosed | assay_results with long composites | s.3.3(2)(d) | MUST | LLM |
| CA-EX-06 | Drilling, sampling, recovery or other factors that could materially affect accuracy/reliability | assay_results | s.3.3(2)(e) | MUST | LLM |
| CA-EX-07 | Analytical/testing procedures, sample size, **name and location** of each lab, and any lab relationship to the issuer | assay_results | s.3.3(2)(f) | MUST | HYB (lab_mention) |
| CA-BL-01 | Headline/highlights are not only the best intercepts without context; disclosure as a whole is factual, complete and balanced | assay_results + headline_present | 43-101CP s.3.5; CP general guidance (6) on misleading disclosure | SHOULD | LLM |

Why it matters (CSA Staff Notice 43-309, 130 presentations): 67% had no QA/QC summary, 71% no lab
name/location, 38% omitted true widths, 42% omitted higher-grade intervals, 64% no data verification.

**Mineral resources & reserves**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-MR-01 | Only CIM categories (Inferred/Indicated/Measured; Probable/Proven). Flag terms like "PEM category", "geological resource", "in-situ resource", "potential resource" | resources or reserves | s.2.2(a) | MUST | HYB |
| CA-MR-02 | Each category reported separately; if reserves are included in resources, that is stated | resources + reserves | s.2.2(b) | MUST | HYB |
| CA-MR-03 | Inferred not added to other categories (no M+I+I totals) | resources | s.2.2(c) | MUST | DET |
| CA-MR-04 | If contained metal is given, quantity and grade are given for each category | resources | s.2.2(d) | MUST | DET |
| CA-MR-05 | Effective date of the estimate | resources or reserves | s.3.4(a) | MUST | HYB |
| CA-MR-06 | Quantity and grade for each category | resources or reserves | s.3.4(b) | MUST | DET |
| CA-MR-07 | Key assumptions, parameters and methods (incl. cut-off grade and metal prices) | resources or reserves | s.3.4(c) | MUST | LLM |
| CA-MR-08 | Known legal, political, environmental or other risks that could materially affect potential development | resources or reserves | s.3.4(d) | MUST | LLM |
| CA-MR-09 | If an economic analysis includes resources: an equally prominent statement that resources that are not reserves do not have demonstrated economic viability | economic_analysis + resources | s.3.4(e) | MUST | HYB + STYLE |

**Restricted disclosure**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-RD-01 | No quantity/grade/metal content for a deposit not categorized as a resource/reserve (unless presented as an exploration target per s.2.3(2) or historical estimate per s.2.4) | any tonnage+grade not tied to a CIM category | s.2.3(1)(a) | MUST | LLM |
| CA-RD-02 | No economic analysis that includes or is based on inferred resources (except a PEA meeting s.2.3(3)); not based on historical estimates or exploration targets either | economic_analysis | s.2.3(1)(b); 43-101CP s.2.3 | MUST | LLM |
| CA-RD-03 | No gross metal or mineral value of a deposit, sample or intercept (e.g., "$2 billion of gold in the ground") | money_figure near metal content | s.2.3(1)(c); 43-101CP s.2.3 | MUST | HYB |
| CA-RD-04 | A metal-equivalent grade is shown only if each metal's grade is also disclosed | metal_equivalent | s.2.3(1)(d) | MUST | DET |
| CA-RD-05 | Best practice: metal-equivalent calculation also states prices, recoveries and formula | metal_equivalent | industry practice (see AU-ME-01) | CHECK | DET |

**Exploration targets, PEAs and studies**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-ET-01 | Exploration target given as **ranges** of potential quantity and grade | exploration_target | s.2.3(2) | MUST | DET |
| CA-ET-02 | Equal-prominence statement that the target is conceptual, exploration is insufficient to define a resource, and it is uncertain further exploration will delineate one | exploration_target | s.2.3(2)(a) | MUST | HYB + STYLE |
| CA-ET-03 | States the basis on which the potential quantity and grade were determined | exploration_target | s.2.3(2)(b) | MUST | LLM |
| CA-PEA-01 | PEA using inferred resources: equal-prominence caution that it is preliminary, includes inferred resources too speculative geologically to have economic considerations applied to be categorized as reserves, and there is no certainty it will be realized | pea | s.2.3(3)(a) | MUST | HYB + STYLE |
| CA-PEA-02 | States the basis for the PEA and its qualifications/assumptions | pea | s.2.3(3)(b) | MUST | LLM |
| CA-PEA-03 | If a PFS/FS already exists: states the PEA's impact on it / whether it remains current | pea + pfs_fs_terms | s.2.3(3)(c); 43-101CP s.2.3(4) | MUST | LLM |
| CA-PEA-04 | The cautionary statement appears **each time** PEA results appear, with equal type size and placed near them | pea | 43-101CP s.2.3(6) | MUST | STYLE |
| CA-ST-01 | "Pre-feasibility study"/"feasibility study" used only for studies meeting the s.1.4 definitions — ask the user to confirm | pfs_fs_terms | s.2.3(4) | CHECK | LLM |
| CA-ST-02 | A production decision not based on a feasibility study is disclosed as such, with the added uncertainty and risk | production_decision | 43-101CP s.4.2(6) | SHOULD | LLM |

Why it matters (CSA SN 43-309): 79% of exploration-target disclosures and 56% of PEA disclosures
were non-compliant; 50% lacked the "resources are not reserves" caution.

**Historical & foreign-code estimates**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-HE-01 | Source and date — the **original** source, not a third-party database | historical_estimate | s.2.4(a); 43-101CP s.2.4(2) | MUST | LLM |
| CA-HE-02 | Comment on relevance and reliability | historical_estimate | s.2.4(b) | MUST | LLM |
| CA-HE-03 | Key assumptions, parameters and methods (to the extent known) | historical_estimate | s.2.4(c) | MUST | LLM |
| CA-HE-04 | Whether it uses categories other than CIM, and which | historical_estimate | s.2.4(d) | MUST | LLM |
| CA-HE-05 | Any more recent estimates or data | historical_estimate | s.2.4(e) | MUST | LLM |
| CA-HE-06 | Work needed to upgrade/verify it as current | historical_estimate | s.2.4(f) | MUST | LLM |
| CA-HE-07 | Equal-prominence statement that a QP has not done sufficient work to classify it as current and the issuer is not treating it as current. "Not NI 43-101 compliant" alone is **not enough** | historical_estimate | s.2.4(g); CSA SN 43-309 | MUST | HYB + STYLE |
| CA-HE-08 | Not treated as current: not used in economics, not added to current estimates, not described as being "built on" | historical_estimate | 43-101CP s.2.4(5) | MUST | LLM |
| CA-FC-01 | Estimate described under a foreign code (JORC, SAMREC, S-K 1300…): Canadian issuers may rely on an acceptable foreign code only in limited cases (NI 43-101 Part 7); otherwise present it as a historical estimate. Ask user to confirm with QP | foreign_code_estimate | NI 43-101 Part 7, s.2.4; OSC Refilings list (Rock Tech Lithium, Feb 2025) | CHECK | LLM |

**Technical report triggers**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-TR-01 | First disclosure (or material change) of resources, reserves or PEA results on a material property → a technical report must be filed within 45 days. Remind the user; suggest stating it in the release | first_disclosure + (resources or reserves or pea) + material_project | s.4.2(1)(j), s.4.2(5)(a) | CHECK | LLM |
| CA-TR-02 | A release announcing a technical report filing reconciles material differences with earlier disclosure | technical_report_filed | s.4.2(5)(b) | MUST | LLM |
| CA-EC-02 | Economic projections (production rate, capex/opex, cash flows) may trigger a technical report — confirm one supports them | economic_analysis | CSA SN 43-309; s.4.2 | CHECK | LLM |

**Language, adjacent properties, economics, forward-looking info**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| CA-LN-01 | "Ore" not used for mineral resources (potentially misleading) | resources or exploration | 43-101CP s.2.3 | SHOULD | HYB |
| CA-LN-02 | No promotional/misleading terms: "world-class", "spectacular/exceptional results", "production ready", "management estimates" | always | CSA SN 43-309 (38% of presentations); 43-101CP general guidance (6) | SHOULD | HYB |
| CA-ADJ-01 | Adjacent-property info clearly separated from the issuer's property; no implication of similar results | adjacent_property | 43-101CP s.3.3 | SHOULD | LLM |
| CA-EC-01 | Economic results include after-tax figures, not only pre-tax | economic_analysis | CSA SN 43-309 (37% pre-tax only) | SHOULD | LLM |
| CA-EC-03 | Metal price assumptions stated for estimates/economics | resources or economic_analysis | s.3.4(c); CSA SN 43-309 (30% missed) | SHOULD | DET |
| CA-FL-01 | Material forward-looking info is identified as such, with material risk factors and material factors/assumptions (not boilerplate) | forward_looking | NI 51-102 s.4A.3 | SHOULD | LLM |

### 12.2 Australia — `au-asx-ch5-jorc2012`

**Competent person**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-CP-01 | Full CP statement: info is based on and fairly represents info prepared by a **named** CP; whether the CP is an employee/related party, and if not, their employer; the CP's professional organisation | new or materially changed exploration results or estimates, material project | ASX LR 5.22(a)–(c); JORC cl.9 | MUST | HYB |
| AU-CP-02 | Reminder: the CP's prior written consent to form and context is required | as AU-CP-01 | LR 5.22; JORC cl.9 | CHECK | DET |
| AU-CP-03 | Streamlined CP statement only for previously reported, unchanged info; cross-references the original announcement; confirms no new material info (and, for estimates, assumptions unchanged) | streamlined_cp_statement | LR 5.23 | MUST | LLM |
| AU-CP-04 | Streamlined CP statement **not** used for an exploration target | exploration_target + streamlined_cp_statement | ASX Compliance Update 08/24; JORC cl.17 | MUST | DET |

**Exploration results**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-ER-01 | JORC Table 1 Sections 1 and 2 attached as an appendix, explaining any criteria judged not material | new exploration results, material project | LR 5.7.1 | MUST | HYB |
| AU-ER-02 | Drill-hole table with collar easting, northing, RL/elevation, dip, azimuth, down-hole width and depth, end-of-hole depth — or an explanation why omitted | drilling_results, material project | LR 5.7.2; JORC Table 1 s.2 "Drill hole Information" | MUST | DET |
| AU-ER-03 | Relationship between mineralisation width and intercept length stated; if unknown, a clear statement such as "down hole length, true width not known" | assay_results | JORC Table 1 s.2 | MUST | HYB |
| AU-ER-04 | Data aggregation stated: weighting, top-cuts, cut-off grades; how short high-grade and long low-grade lengths were combined (with examples) | assay_results | JORC Table 1 s.2 | MUST | LLM |
| AU-ER-05 | Balanced reporting: no isolated assays/holes without context; representative low and high grades/widths | exploration_info | JORC cl.19; Table 1 s.2 | MUST | LLM |
| AU-ER-06 | Headline/title is not only the best/highest grade when that result is unrepresentative | headline_present + assay_results | ASX GN8 s.4.14; Compliance Update 01/25 | MUST | LLM |
| AU-ER-07 | Plans/sections (incl. collar plan) for significant discoveries | significant discovery language | JORC cl.19; Table 1 s.2 "Diagrams" | SHOULD | LLM |
| AU-ER-08 | No unreasonable implication of an economic discovery; no tonnage/grade assigned to exploration results (unless an exploration target under cl.17) | exploration_info | JORC cl.18–19 | MUST | LLM |

**Metal equivalents & visual estimates**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-ME-01 | Metal equivalents include: each metal's grade; assumed price per metal (a "spot price" reference alone is not enough); assumed recovery per metal and its basis; the company's opinion that all elements have reasonable potential to be recovered and sold; the formula | metal_equivalent | JORC cl.50; Compliance Update 01/25 | MUST | HYB |
| AU-ME-02 | Recoveries are stated (if not, 100% is implied and ASX may require a retraction) | metal_equivalent | JORC cl.50; Compliance Update 01/25 | MUST | DET |
| AU-VE-01 | Visual estimates include: nature of occurrence; minerals observed; abundance estimates per interval in a table; expected timing of assays | visual_estimate (incl. photos suggesting mineralisation) | Compliance Update 04/23 | MUST | LLM |
| AU-VE-02 | Proximate caution that visual estimates are no substitute for lab analysis and may not show impurities/deleterious properties | visual_estimate | Compliance Update 04/23 & 08/24 | MUST | HYB + STYLE |

**Exploration targets**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-ET-01 | Ranges of tonnage **and** grade; the words "Resource"/"Reserve" are not used for the target | exploration_target | JORC cl.17 | MUST | DET |
| AU-ET-02 | Same paragraph as the first mention: conceptual; insufficient exploration to estimate a Mineral Resource; uncertain further exploration will result in one | exploration_target | JORC cl.17; Compliance Update 08/24 | MUST | HYB + STYLE |
| AU-ET-03 | Detailed basis incl. level of exploration done; planned testing and timeframe | exploration_target | JORC cl.17 | MUST | LLM |
| AU-ET-04 | The exploration target is not a headline statement | exploration_target + headline_present | JORC cl.17 | MUST | DET |
| AU-ET-05 | Full CP statement every time | exploration_target | JORC cl.17; Compliance Update 08/24 | MUST | DET |

**Historical & foreign estimates** (material project)

| ID | What must be true | Source | Sev | Kind |
|---|---|---|---|---|
| AU-HF-01 | Source and date | LR 5.12.1 | MUST | LLM |
| AU-HF-02 | Whether non-JORC categories are used and how they differ | LR 5.12.2 | MUST | LLM |
| AU-HF-03 | Relevance and materiality to the entity | LR 5.12.3 | MUST | LLM |
| AU-HF-04 | Reliability, referring to relevant Table 1 criteria | LR 5.12.4 | MUST | LLM |
| AU-HF-05 | Known work programs, key assumptions, mining/processing parameters and methods | LR 5.12.5 | MUST | LLM |
| AU-HF-06 | More recent estimates or data | LR 5.12.6 | MUST | LLM |
| AU-HF-07 | Work needed to verify as JORC resources/reserves | LR 5.12.7 | MUST | LLM |
| AU-HF-08 | Proposed timing of that work and how it will be funded | LR 5.12.8 | MUST | LLM |
| AU-HF-09 | Proximate, equal-prominence caution: historical/foreign and not JORC-reported; CP has not done sufficient work to classify; uncertain they can be reported under JORC after more work (copy exact wording from LR 5.12.9) | LR 5.12.9 | MUST | HYB + STYLE |
| AU-HF-10 | Named CP statement that the info accurately represents available data and studies, with 5.22(b)–(c) details | LR 5.12.10 | MUST | HYB |
| AU-HF-11 | Not used in a scoping/PFS/FS economic analysis (unless a qualifying foreign estimate) | LR 5.11 | MUST | LLM |
| AU-HF-12 | Later reports: cross-reference the first announcement, confirm no new material info, keep the 5.12.9 caution | LR 5.13 | MUST | LLM |

**Mineral resources & ore reserves**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-MR-01 | Categories specified; no combining without individual details; contained metal only with tonnes and grade; no "global resource" without categories; resources not aggregated with reserves | resources | JORC cl.26; Compliance Update 08/24 | MUST | DET |
| AU-MR-02 | Basis (and timeframe) for reasonable prospects of eventual economic extraction | resources | JORC cl.20 | MUST | LLM |
| AU-MR-03 | First/materially changed estimate: fair and balanced summary of geology & interpretation; sampling & sub-sampling; drilling techniques; classification criteria (incl. drill/data spacing); sample analysis method; estimation methodology; cut-off grade(s) and basis; mining, metallurgical and other modifying factors | new resources, material project | LR 5.8.1 | MUST | LLM (one sub-check per item) |
| AU-MR-04 | JORC Table 1 Sections 1–3 appendix | new resources, material project | LR 5.8.2 | MUST | HYB |
| AU-OR-01 | First/materially changed reserves: LR 5.9.1 summary items + Table 1 Sections 1–4; state whether resources are inclusive of or additional to reserves | new reserves, material project | LR 5.9; JORC cl.26/34; Compliance Update 08/24 | MUST | LLM |

**Production targets, forecasts, scoping studies**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-PT-01 | Not based solely on an exploration target, solely on inferred + exploration target, or on historical/foreign estimates (other than qualifying foreign estimates) | production_target | LR 5.15 | MUST | LLM |
| AU-PT-02 | All material assumptions; statement that underpinning estimates were prepared by a CP under JORC; proportions of each category and exploration target | production_target | LR 5.16.1–5.16.3 | MUST | LLM |
| AU-PT-03 | If inferred resources underpin it: proximate, equal-prominence caution using the exact LR 5.16.4 wording (it begins "There is a low level of geological confidence associated with inferred mineral resources") — **copy the full text from the rule** | production_target + inferred | LR 5.16.4 | MUST | HYB + STYLE |
| AU-PT-04 | If an exploration target underpins it: reasonable basis + caution | production_target + exploration_target | LR 5.16.5 | MUST | LLM |
| AU-PT-05 | If based solely on inferred resources: reasonable basis, confidence level, independent CP technical report, caution | production_target | LR 5.16.6 | MUST | LLM |
| AU-PT-06 | Forecast financial info from a production target: material assumptions; the target with all 5.16 info; effect of excluding an exploration target if it is a significant part | forecast_financials | LR 5.17 | MUST | LLM |
| AU-SS-01 | Scoping study caution in the same paragraph or immediately after: low-level study; insufficient to support reserves or assure an economic case; no certainty conclusions will be realised | scoping_study | JORC cl.38; ASX scoping study guidance | MUST | HYB + STYLE |

**Presentation & language rules**

| ID | What must be true | Applies when | Source | Sev | Kind |
|---|---|---|---|---|---|
| AU-PX-01 | Every required cautionary statement is proximate (same page; same or immediately preceding/following paragraph) and equally prominent (same font type, size, colour; heading if the info is a heading; same emphasis) | any rule needing a caution | ASX GN31 s.2.6; Compliance Update 08/24 | MUST | STYLE |
| AU-PR-01 | Presentations: new or materially changed Chapter 5 info was first released as a stand-alone announcement (ask user to confirm) | doc_type = presentation + new info | Compliance Update 08/24 | MUST | LLM |
| AU-PC-01 | Peer comparisons: categories and grades disclosed; no comparing exploration targets with resources/reserves; development-stage differences disclosed; source, date and assumptions of peer data | peer_comparison | Compliance Update 08/24 | SHOULD | LLM |
| AU-LN-01 | Factual, clear, objective; no emotive language or vague terms like "single digit"/"double digit" | always | Compliance Update 08/24 | SHOULD | HYB |

### 12.3 Integrity checks — `common-integrity` (both regimes)

| ID | What must be true | Sev | Kind |
|---|---|---|---|
| GEN-AR-01 | Contained metal ≈ tonnes × grade ÷ 31.1035 (g → troy oz) for precious metals, or tonnes × % for base metals, within ±2% (rounding). Show the calculation in the finding | SHOULD | DET |
| GEN-AR-02 | Category subtotals add up to stated totals | SHOULD | DET |
| GEN-UN-01 | Units are clear and consistent (g/t vs oz/t vs ppm vs %; t vs kt vs Mt; m vs ft). Conversions use fixed constants in code (1 oz/t ≈ 34.2857 g/t; 1 ppm = 1 g/t) — never the LLM | SHOULD | DET |
| GEN-CS-01 | The same figure is quoted identically in headline, body and tables | SHOULD | DET |
| GEN-SF-01 | No false precision in estimates (e.g., "1,234,567 oz" in a resource) | CHECK | DET |
| GEN-DT-01 | Estimates have an effective date; drill results have dates or programme context | CHECK | DET |

---

## 13. Report & UI

- **Input page**: paste box + file upload (.docx, .pdf, .txt; .pptx in v2) + the 4 questions.
- **Results page**: left = document with highlighted spans (red = fail, amber = needs review);
  right = findings list grouped MUST / SHOULD / CHECK, each card showing: rule ID, title, the quote,
  plain explanation, suggested fix (copy button), source reference with link.
- **Summary bar**: counts by status. Never the word "compliant".
- **Export**: HTML/PDF report for the QP/lawyer; JSON via API.
- **Footer on every report**: "Retractless is a pre-check tool, not legal or professional advice.
  A qualified person and legal counsel must review all disclosure."
- **Privacy notice** on the upload page: what is sent to the AI provider, retention, deletion.

---

## 14. Testing & evaluation

1. **Unit tests** for every detector and deterministic evaluator (edge cases: commas in numbers,
   ranges with en-dashes, "@" vs "over", ft vs m, French accents in designations).
2. **Rule fixture tests** auto-generated from YAML: each rule needs ≥3 fail and ≥3 pass fixtures.
3. **LLM tests** use recorded responses (no network in CI). A separate `make eval-live` runs real calls.
4. **Golden set (real cases)** in `tests/golden/`: each case = original document + expected rule IDs.
   Seed it from the OSC **Refilings and Errors List** (section 18), e.g.:
   - Rock Tech Lithium (release of 20 Feb 2025): JORC estimate presented by a Canadian issuer, no
     technical report within 45 days → expect CA-FC-01, CA-TR-01, CA-HE-07.
   - Laurion Mineral Exploration (presentation/website): QP not named; historical estimate presented
     improperly → expect CA-QP-01, CA-HE-01…07.
   - AbraSilver: silver-equivalent disclosure issues → expect CA-RD-04/CA-RD-05.
   - Voyager Metals (release of 25 Jul 2022) and Neo Performance Materials (release of 22 Aug 2022):
     releases that needed clarification → label after reading the originals.
   Find the original documents on SEDAR+, company websites or newswire archives; skip any case whose
   original text can't be found. Add ASX examples the same way. Add 10 "clean" releases from large
   producers as negative controls.
5. **Metrics** (script in `tests/eval/`): per-rule recall on fail fixtures (target ≥ 0.9), false-positive
   rate on clean controls, `needs_review` rate. CI fails if recall drops versus the last baseline.
6. **Human review** before launch: a QP reviews 20 reports and marks each finding correct/incorrect.

---

## 15. Milestones (one per session; stop after each)

| # | Deliverable | Done when |
|---|---|---|
| M0 | Repo scaffold, CI, domain models, rule-pack JSON schema + YAML loader, 5 sample rules | `pytest`, `ruff`, `mypy --strict` all green; invalid YAML fails CI |
| M1 | Parsers: text/markdown/docx → `Document` with blocks, offsets, styles | Round-trip tests: every block's text equals `text[start:end]` |
| M2 | All detectors in section 9 | Unit tests for every example in the table |
| M3 | Deterministic evaluators: CA-RD-03, CA-RD-04, CA-MR-03, CA-MR-04, CA-MR-06, CA-EC-03, CA-LN-01/02, AU-ER-02, AU-ME-02, AU-ET-01/04/05, AU-CP-04, AU-MR-01, AU-LN-01, GEN-*; CLI `retractless check` | Fixture tests green; CLI prints a findings table |
| M4 | Classifier (profile flags) + rule selector + the 4 user questions | Each flag has tests; selector tests per regime |
| M5 | LLM port + one provider adapter + evidence verifier + cache; implement LLM rules group by group (QP/DV → exploration → resources → restricted → ET/PEA/HE → AU ER → AU ME/VE → AU HF → AU PT/SS → presentations/peers) | Recorded-response tests green; verifier drops fake quotes |
| M6 | FastAPI + Next.js UI with highlights and export | End-to-end test: upload → report |
| M7 | PDF parsing with font info + prominence/proximity evaluator (all STYLE checks) | Tests with real .docx/.pdf samples |
| M8 | Golden set + eval report | Report generated in CI |
| M9 | Privacy hardening: no content in logs, auto-delete, provider retention settings, optional local model | Checklist reviewed |
| M10 | Stubs + mapping tables for `ca-ni43101-proposed-2025` and `au-asx-ch5-jorc2026` | Packs load; marked "not in force" |

---

## 16. Coding standards

- Python: type hints everywhere, Pydantic v2 frozen models, `ruff` + `mypy --strict`, no global state,
  small functions (< 40 lines), docstrings that cite rule IDs.
- Every evaluator has the signature
  `evaluate(document, facts, profile, context, rule) -> Finding` and lives behind a registry keyed
  by `rule.check.evaluator`.
- No business logic in API routes or UI.
- No network calls in unit tests. Secrets only from environment variables.
- **Never log document text.** Log rule IDs, statuses, durations, error types only.
- TypeScript: `strict: true`, no `any`, API types generated from the FastAPI OpenAPI schema.

---

## 17. Out of scope for v1 (do not build)

US S-K 1300; full review of technical reports (Form 43-101F1) or full JORC Table 1 content quality;
oral statements; social media; MD&A/AIF; automatic rewriting of whole releases; any feature that
publishes or files documents; any wording that suggests legal advice or "compliance certification".

---

## 18. Sources (fetch exact wording from these; do not rely on memory)

**Canada**
- NI 43-101 unofficial consolidation (amendments effective 9 June 2023):
  https://osc.ca/sites/default/files/2024-04/ni_20230609_43-101_unofficial-consolidation.pdf
- Companion Policy 43-101CP consolidation:
  https://osc.ca/sites/default/files/2024-04/ni_20230609_43-101cp_unofficial-consolidation.pdf
- BCSC instrument page (current + proposed replacement, June 2025):
  https://www.bcsc.bc.ca/securities-law/law-and-policy/instruments-and-policies/4-distribution-requirements/current/43-101
- CSA Staff Notice 43-309 (review of 130 investor presentations — non-compliance rates):
  https://www.osc.ca/en/securities-law/instruments-rules-policies/4/43-309/csa-staff-notice-43-309-review-website-investor
- CSA Staff Notice 43-311 (review of resource estimates in technical reports):
  https://www.fcnb.ca/sites/default/files/2020-06/CSAN-2020-06-05-E.pdf
- OSC Refilings and Errors List (real corrective cases; several pages):
  https://www.osc.ca/fr/node/465861
- NI 51-102 Part 4A forward-looking information — CSA Staff Notice 51-330:
  https://www.bcsc.bc.ca/-/media/PWS/Resources/Securities_Law/Policies/Policy5/51330_CSA_Staff_Notice.pdf

**Australia**
- ASX Listing Rules Chapter 5: https://asxonline.com/static/companies/files/listings/chapters/Chapter05.pdf
- ASX Guidance Note 31 (Reporting on mining activities): https://asxonline.com/static/companies/files/listings/guidance/gn31_reporting_on_mining_activities.pdf
- JORC Code 2012: https://jorc.org/docs/jorc_code2012.pdf
- ASX Compliance Update 04/23 (visual estimates): https://www.asx.com.au/content/dam/asx/documents/listings/compliance-updates/2023/listed-at-compliance-update-apr-2023.pdf
- ASX Compliance Update 08/24 (investor presentations, proximate cautions, CP statements, peers): https://asx.com.au/content/dam/asx/documents/listings/compliance-updates/2024/listed-at-compliance-update-25-july-2024.pdf
- ASX Compliance Update 01/25 (balanced headers, metal equivalents): https://www.asx.com.au/content/dam/asx/documents/listings/compliance-updates/2025/listed-at-compliance-update-18-february-2025.pdf
- ASX guidance on reporting scoping studies: https://www.asx.com.au/content/dam/asx/about/compliance/asx-guidance-on-reporting-scoping-studies-with-checklist.pdf
- JORC Code review status (Aug 2026): https://www.jorc.org/docs/Update-on-the-JORC-Code-Review-August-2026.pdf
