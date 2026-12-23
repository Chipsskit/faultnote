# `make` alone shows this list.
.DEFAULT_GOAL := help
UV := cd backend && uv run

help:       ## Show the commands
	@grep -E '^[a-z-]+: .*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

setup:      ## Install everything and create .env
	cd backend && uv sync
	npm install
	test -f .env || cp .env.example .env

db:         ## Start Postgres in Docker
	docker compose up -d --wait db

prepare:    ## Create the tables, load the docs and the demo project
	$(UV) faultnote prepare

build:      ## Build the web page, which the server delivers
	npm run build --workspace web

run:        ## Start FaultNote on http://localhost:8000
	$(UV) faultnote serve

web:        ## Start the web page with live reload on http://localhost:5173 (needs `make run` too)
	npm run dev --workspace web

check:      ## Lint, types and all tests except the browser
	$(UV) ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
	npm run lint --workspace web && npm run typecheck --workspace web && npm test --workspace web
	npm run typecheck --workspace lab

e2e: build  ## Browser tests against the real server
	npm run e2e --workspace web

gate:       ## Replay the recorded answers. Fails when a change made them worse
	$(UV) python -m evals.run gate --model qwen3-0.6b

eval:       ## Measure everything with the model in .env, then write the report
	$(UV) python -m evals.run retrieval
	$(UV) python -m evals.run triage --split dev
	$(UV) python -m evals.run triage --split test --methods rules-error rules-evidence rules-clear model-error workflow-v2 agent-v2 cascade-v2 cascade_agent-v2
	$(UV) python -m evals.run ask
	$(UV) python -m evals.run injection
	$(UV) python -m evals.run report

lab:        ## Break the demo apps again and record new failures
	npm run generate --workspace lab

.PHONY: help setup db prepare build run web check e2e gate eval lab
