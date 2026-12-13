# Retractless developer tasks. Backend uses uv; frontend uses npm.
BACKEND := cd backend &&
FRONTEND := cd frontend &&

.PHONY: all lint types test validate-rules eval eval-live api frontend-install frontend-check openapi ci

all: ci

lint:
	$(BACKEND) uv run ruff check . && uv run ruff format --check .

types:
	$(BACKEND) uv run mypy

test:
	$(BACKEND) uv run pytest

validate-rules:
	$(BACKEND) uv run retractless validate-rules

eval:
	$(BACKEND) uv run python -m tests.eval.run_eval --check-baseline

# Real LLM calls (needs RETRACTLESS_LLM_PROVIDER + API key). Never run in CI.
eval-live:
	$(BACKEND) RETRACTLESS_LIVE=1 uv run pytest -m live -q

api:
	$(BACKEND) uv run uvicorn retractless.interface.api:app --reload --port 8000

openapi:
	$(BACKEND) uv run python -m retractless.interface.api --export-openapi ../frontend/openapi.json
	$(FRONTEND) npx openapi-typescript openapi.json -o lib/api-types.ts

frontend-install:
	$(FRONTEND) npm ci

frontend-check:
	$(FRONTEND) npm run typecheck && npm run lint && npm test && npm run build

ci: lint types validate-rules test eval
