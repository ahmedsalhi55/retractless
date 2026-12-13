# Privacy checklist (milestone M9)

Draft releases about drill results are **material non-public information** (SPEC 3.5). This
checklist lists what the code does today and how it is tested. **A person must review and sign it
off** before production use - the "Reviewed" column is intentionally empty.

| # | Control | Implementation | Test | Reviewed |
|---|---|---|---|---|
| 1 | Nothing is sent to an AI provider by default | `RETRACTLESS_LLM_PROVIDER` defaults to `none`; judgment checks return `needs_review` | `tests/unit/test_privacy.py::test_defaults_send_nothing_and_store_nothing` | ☐ |
| 2 | Drafts are not stored | Parsing and checks run in memory; the CLI writes only the report file you ask for | `test_cli_check_writes_no_files_besides_the_report` | ☐ |
| 3 | Uploads are deleted after the check | API reads the upload into memory and closes it (deletes any spooled temp file) | `tests/unit/test_api.py::test_upload_leaves_no_temp_files` | ☐ |
| 4 | Logs never contain document text | `MetadataOnlyFormatter` writes only the event name and allow-listed fields (rule IDs, statuses, durations, error types); message arguments and other fields are dropped | `test_formatter_drops_arguments_and_unknown_fields`, `test_cli_logs_contain_no_document_text`, `tests/unit/test_llm_evaluator.py::test_logs_never_contain_document_text` | ☐ |
| 5 | LLM cache stays in memory | `InMemoryLLMCache` by default; the on-disk cache is opt-in (`RETRACTLESS_LLM_CACHE_DIR`) and documented as containing quotes | `test_defaults_send_nothing_and_store_nothing` | ☐ |
| 6 | What is sent is stated | Judgment checks send the blocks around the rule's trigger text (documents above 20,000 characters are cut). The AI second check sends the **whole draft** for each rule-based failure it re-reads, because the missing item may be anywhere; the privacy notice and the AI settings screen say so | `LLMEvaluator._excerpt_blocks`, `LLMEvaluator.verify_failure` (code review) | ☐ |
| 7 | Provider retention | **Action for you:** arrange zero/minimal data retention in your provider agreement (for Anthropic, ask about Zero Data Retention for your organization) and describe it in `RETRACTLESS_PROVIDER_RETENTION_NOTE` so the upload page shows it | Privacy notice: `GET /api/privacy` | ☐ |
| 8 | Self-hosted / local model option | "Local model (Ollama)" in AI settings, or `RETRACTLESS_LLM_PROVIDER=ollama` / `other` (any OpenAI-compatible server on your hardware). Ollama cloud models (which run on Ollama's servers) are not offered in the list | `tests/unit/test_ai_providers.py::test_ollama_lists_only_models_on_this_computer` | ☐ |
| 9 | Browser never calls third parties | Next.js proxies `/api/*` to the backend (`frontend/next.config.ts`) | Code review | ☐ |
| 10 | Privacy notice on the upload page | `frontend/components/CheckForm.tsx` shows what is sent, retention, storage and deletion | Manual check in the browser | ☐ |
| 11 | No keys in the product | No key is shipped or stored in the repository. Keys come from the environment, or from the user in AI settings (below) | Code review | ☐ |
| 12 | A key typed in the app is not kept by the server | Kept in the user's browser (session storage, or local storage only if "remember on this device" is ticked); sent to the backend in the `X-AI-Key` header with each request, used for that request, never stored, logged or returned; provider error messages are cleaned of anything key-shaped | `tests/unit/test_ai_providers.py::test_api_check_uses_the_settings_sent_and_never_echoes_or_logs_the_key`, `frontend/lib/ai.test.ts` | ☐ |
| 13 | Cloud AI needs explicit consent | A cloud provider cannot be saved until the user ticks that drafts go to that provider under their own account and they checked its terms | `frontend/lib/ai.test.ts` ("needs consent") + manual check | ☐ |
| 14 | Provider address cannot reach internal services | Fixed address for named providers; editable addresses must be `https`, or `http` on this computer only; credentials in the URL and private/link-local IP addresses are refused. (Host names that resolve to private addresses are not checked: restrict outbound traffic if you host the app) | `tests/unit/test_ai_providers.py::test_rejected_addresses` | ☐ |
| 15 | Downloads do not re-send the draft | HTML/PDF reports are rendered from the finished result (`POST /api/render`); JSON is saved by the browser | `tests/unit/test_ai_providers.py::test_api_render_uses_the_finished_result` | ☐ |

Not done yet (needs a decision or infrastructure): authentication/authorization for the API,
TLS termination, rate limiting, data-residency choice (`inference_geo`), and an incident process.

Reviewed by: ____________________  Date: __________
