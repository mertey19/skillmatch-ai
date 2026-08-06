# CV Job Matcher — developer entry points.
# Every target below is expected to actually run; nothing here is decorative.

SHELL := /bin/sh
PY ?= python
NPM ?= npm
BACKEND := backend
FRONTEND := frontend

.DEFAULT_GOAL := help
.PHONY: help install install-backend install-frontend install-ml dev backend frontend \
        test test-backend test-frontend lint lint-backend lint-frontend typecheck \
        typecheck-backend typecheck-frontend format format-check e2e evaluate \
        evaluate-lexical demo-data demo-data-check openapi \
        docker-up docker-down docker-build docker-logs clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ------------------------------------------------------------------ install
install: install-backend install-frontend ## Install backend + frontend dependencies

install-backend: ## Install backend runtime + dev dependencies
	cd $(BACKEND) && $(PY) -m pip install -r requirements-dev.txt

install-ml: ## Install the optional transformer stack (torch, sentence-transformers)
	cd $(BACKEND) && $(PY) -m pip install -r requirements-ml.txt

install-frontend: ## Install frontend dependencies
	cd $(FRONTEND) && $(NPM) install

# ---------------------------------------------------------------------- dev
dev: ## Print how to run both dev servers (they need two terminals)
	@echo "Terminal 1:  make backend"
	@echo "Terminal 2:  make frontend"

backend: ## Run the FastAPI dev server on :8000
	cd $(BACKEND) && $(PY) -m uvicorn app.main:app --reload --port 8000

frontend: ## Run the Vite dev server on :5173
	cd $(FRONTEND) && $(NPM) run dev

# -------------------------------------------------------------------- tests
test: test-backend test-frontend ## Run every automated test

test-backend: ## pytest with coverage
	cd $(BACKEND) && $(PY) -m pytest --cov=app --cov-report=term-missing

test-frontend: ## Vitest unit/component tests
	cd $(FRONTEND) && $(NPM) run test

e2e: ## Playwright end-to-end tests (needs a running stack)
	cd $(FRONTEND) && $(NPM) run e2e

# --------------------------------------------------------------- lint/types
lint: lint-backend lint-frontend ## Lint everything

lint-backend: ## Ruff lint + format check
	cd $(BACKEND) && $(PY) -m ruff check . && $(PY) -m ruff format --check .

lint-frontend: ## ESLint
	cd $(FRONTEND) && $(NPM) run lint

typecheck: typecheck-backend typecheck-frontend ## Type-check everything

typecheck-backend: ## mypy strict
	cd $(BACKEND) && $(PY) -m mypy app

typecheck-frontend: ## tsc --noEmit
	cd $(FRONTEND) && $(NPM) run typecheck

format: ## Auto-format backend and frontend
	cd $(BACKEND) && $(PY) -m ruff format . && $(PY) -m ruff check --fix .
	cd $(FRONTEND) && $(NPM) run format

format-check: ## Verify formatting without writing
	cd $(BACKEND) && $(PY) -m ruff format --check .
	cd $(FRONTEND) && $(NPM) run format:check

# --------------------------------------------------------------- evaluation
evaluate: ## Evaluate with the real model -> evaluation/results/
	cd $(BACKEND) && $(PY) scripts/evaluate_matcher.py --transformer

evaluate-lexical: ## Evaluate with the offline fallback -> evaluation/results/lexical/
	cd $(BACKEND) && $(PY) scripts/evaluate_matcher.py

demo-data: ## Regenerate app/data/demo_scenarios.json from scripts/demo_source/
	cd $(BACKEND) && $(PY) scripts/create_demo_data.py

demo-data-check: ## Fail if the committed demo scenarios are out of date
	cd $(BACKEND) && $(PY) scripts/create_demo_data.py --check

openapi: ## Export the OpenAPI schema to docs/openapi.json
	cd $(BACKEND) && $(PY) scripts/export_openapi.py

# ------------------------------------------------------------------- docker
docker-build: ## Build both images
	docker compose build

docker-up: ## Build and start the whole stack on http://localhost:8080
	docker compose up --build

docker-down: ## Stop the stack and remove containers
	docker compose down

docker-logs: ## Tail container logs
	docker compose logs -f

# -------------------------------------------------------------------- clean
clean: ## Remove caches and build artefacts
	cd $(BACKEND) && rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	cd $(FRONTEND) && rm -rf dist coverage playwright-report test-results
