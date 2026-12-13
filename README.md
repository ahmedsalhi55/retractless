# Retractless

**A pre-publication checklist for mining disclosure.** Paste or upload a draft news release,
investor presentation or web page, and Retractless reads it the way a securities regulator's
reviewer would: it works out what the draft discloses (drill results, a resource estimate, a PEA,
a historical estimate, metal-equivalent grades...) and checks it against the disclosure rules for
**Canada (NI 43-101)** and **Australia (ASX Listing Rules Chapter 5 and the JORC Code 2012)**.

Every item points to the sentence in the draft it is about and the rule it comes from.

> **Advisory only.** Retractless is a pre-check, not a compliance opinion. A qualified person
> (competent person) and legal counsel make the final call. Before selling it, have a qualified
> person and a securities lawyer review the rule catalog in `backend/rulepacks/`; exact
> cautionary wordings must be copied from the official texts (rules that need them carry a
> `todo:` with the source URL).

## What the user sees

The draft, with highlights, next to a checklist in four lists:

| List | Meaning |
|---|---|
| **Likely problems** | Only from checks proven reliable on real releases, or problems the optional AI second check confirmed with a quote from the draft. |
| **To confirm** | A rule could not find something (for example the laboratory's location), or found something it is not sure about. The highlighted text shows where it looked. |
| **To read** | Judgment checks that need a reader (for example, whether a caution is prominent enough), unless the AI is allowed to read them. |
| **Found** | Requirements the draft addresses, each with the sentence that covers it. |

Reports can be downloaded as HTML, PDF or JSON.

## Status (December 2026)

Tested on **58 real, published releases** (Canadian, plus a few ASX-listed companies), with every
rule-based finding judged by hand. Full write-up: [`docs/real-world-test-2026-12-12.md`](docs/real-world-test-2026-12-12.md).

- On releases it had never seen, the raw rule-based "fails" were wrong about 7 times in 10
  (wording and table layouts the parser had not seen before). That is why the product is a
  checklist: unproven checks ask the user to confirm instead of declaring a problem.
- In checklist mode, the 58 releases produced **4 likely problems, all correct**, about 2.5 items
  to confirm and 9.5 to read per release.
- Real issues found by unproven rules appear under "To confirm". Example: the release the Ontario
  Securities Commission required Rock Tech Lithium to clarify shows 0 likely problems and 5 items
  to confirm, including the four points the regulator raised.
- Not done yet: review of the rule catalog by a qualified person and a securities lawyer; testing
  on real ASX announcements (the PDFs with JORC Table 1 appendices); pilots with companies to grow
  the list of proven rules; authentication, rate limiting and hosting.

## How it works

1. **Parse** the draft (pasted text, Markdown, `.docx`, `.pdf`), keeping character offsets and,
   for files, formatting (so the prominence of cautions can be checked).
2. **Ask four questions**: which rules (Canada / Australia / both), document type, first
   disclosure or not, material project or not.
3. **Detect facts** with deterministic detectors: grades and widths, resource figures and tables,
   QP / CP statements, laboratories, studies, metal equivalents, dates, legal boilerplate...
4. **Classify** the draft (what kinds of content it contains) and **select** the rules that apply.
5. **Evaluate** each rule: rule-based checks first, AI only as an optional second step. Every
   quote the AI gives is checked against the draft; an unverifiable quote is discarded.
6. **Sort** into the checklist above.

Rules are data: 107 rules in versioned YAML packs (`backend/rulepacks/`), validated against a JSON
Schema, each with its source reference, plain-language requirement, suggested fix, and fail/pass
test fixtures. A rule becomes "proven" (allowed to report a likely problem on its own) only with
evidence from unseen real releases, recorded in its `proven_note`.

## Optional AI second check

Off by default: then nothing leaves the machine. In the app, **AI second check → Set up**:

- **Local model (Ollama)** - free; the draft never leaves the computer.
- **The user's own key** for Anthropic (Claude), OpenAI, DeepSeek, Google Gemini, Mistral, or any
  service that accepts OpenAI-format requests.

The AI re-reads each rule-based finding against the whole draft. It can confirm it (it becomes a
likely problem) or disprove it with a quote (it moves to "To confirm" with the AI's reason). It can
never mark anything as passed. Optionally it also reads the judgment checks.

Privacy: a cloud provider must be agreed to explicitly (drafts go to it under the user's own
account and terms). The key stays in the user's browser, is sent with each check, used for that
request only, and never stored or logged by Retractless. Details:
[`docs/privacy-checklist.md`](docs/privacy-checklist.md).

## Run it

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 20+.

```bash
# API
cd backend && uv sync
uv run uvicorn retractless.interface.api:app --port 8000

# Web app (another terminal) - http://localhost:3000
cd frontend && npm install && npm run dev
```

Command line:

```bash
cd backend
uv run retractless check draft.docx --regime ca                     # checklist as a table
uv run retractless check draft.pdf --regime au --format html -o report.html
uv run retractless check draft.md --strict                          # raw rule results
uv run retractless validate-rules                                   # check the rule packs
```

### Server-side AI settings (optional)

Instead of each user choosing in the app, whoever installs it can set:

| Variable | Values |
|---|---|
| `RETRACTLESS_LLM_PROVIDER` | `none` (default), `anthropic`, `ollama`, `openai`, `deepseek`, `gemini`, `mistral`, `other` |
| `RETRACTLESS_LLM_MODEL` | model name (Anthropic defaults to `claude-opus-5-5`) |
| `RETRACTLESS_LLM_API_KEY` | key for OpenAI / DeepSeek / Gemini / Mistral / other (Anthropic reads `ANTHROPIC_API_KEY`) |
| `RETRACTLESS_LLM_BASE_URL` | address for `ollama` or `other` |
| `RETRACTLESS_LLM_SCOPE` | `all` (default) or `verify` (only re-check rule-based findings) |

## Development

```bash
make ci              # ruff, mypy --strict, rule-pack validation, tests, evaluation baseline
make frontend-check  # TypeScript, ESLint, Vitest, production build
make openapi         # regenerate frontend/lib/api-types.ts from the API
make eval-live       # record AI answers for the judgment-rule fixtures (uses a paid API)
```

## Layout

| Path | What |
|---|---|
| `backend/src/retractless/domain` | Pure models: document, facts, profile, rules, findings |
| `backend/src/retractless/application` | Use case, ports, engine (detectors, classifier, selector, evaluators, clear-evidence gate, AI evaluator, evidence verifier) |
| `backend/src/retractless/infrastructure` | Parsers, YAML rule packs + schema, AI connectors (Anthropic, OpenAI-format, Ollama), renderers (text, JSON, HTML, PDF) |
| `backend/src/retractless/interface` | CLI and REST API (FastAPI) |
| `backend/rulepacks` | The rule packs (rules are data) |
| `backend/tests` | Unit, rule-fixture, golden and evaluation tests; real-world regressions written in our own words |
| `frontend` | Next.js + Tailwind web app |
| `docs` | Real-world test write-up, privacy checklist, sample report |
| `SPEC.md` | The product specification |
