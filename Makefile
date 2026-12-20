# RWA Security Lab - developer commands. Run `make help`.
SHELL := /bin/bash
.DEFAULT_GOAL := help
COMPOSE := docker compose

.PHONY: help bootstrap test test-contracts test-python threat-model diagrams up down smoke e2e-phase2 mutation \
	db-migrate por-report por-fixture security clean

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n",$$1,$$2}'

bootstrap: ## Install pinned Python dependencies (root tools and backend) and check out submodules
	git submodule update --init --recursive
	uv sync --frozen
	cd backend && uv sync --frozen

test: test-contracts test-python ## Run all automated tests

test-contracts: ## Solidity build + tests
	cd contracts && forge build && forge test -vv

test-python: ## Threat model, hygiene and backend tests
	uv run pytest
	cd 01-threat-modeling && uv run --project .. python -m tmtool check
	cd backend && uv run pytest

threat-model: ## Validate the threat model and regenerate derived documents
	cd 01-threat-modeling && uv run --project .. python -m tmtool render

diagrams: ## Syntax-check every Mermaid diagram in the docs (needs Node.js)
	cd tools/mermaid-check && npm ci --no-audit --no-fund --silent
	node tools/mermaid-check/check.mjs $$(git grep -l '```mermaid' -- '*.md') 01-threat-modeling/generated/data-flow-diagram.mmd

up: ## Start Anvil, PostgreSQL and the API (requires .env)
	@test -f .env || (echo "Create .env first: cp .env.example .env and set POSTGRES_PASSWORD" && exit 1)
	$(COMPOSE) up -d --build --wait

down: ## Stop containers (keep database volume)
	$(COMPOSE) --profile crosschain down

smoke: ## End-to-end environment smoke test (stack must be up)
	infrastructure/scripts/env-smoke-test.sh

e2e-phase2: ## Phase 2 end-to-end run on the local Anvil node (stack must be up; needs Foundry and uv on the host)
	infrastructure/scripts/phase2-e2e.sh

mutation: ## Switch off each key Phase 2 control in turn and confirm the Solidity tests fail
	infrastructure/scripts/mutation-check.sh

db-migrate: ## Apply database migrations and load the fictional seed data (stack must be up)
	$(COMPOSE) exec backend python -m app.db.migrate --seed

por-report: ## Regenerate the Module 02 reconciliation scenario report
	cd backend && uv run python -m app.tools.por_demo > ../02-proof-of-reserve/evidence/reconciliation-scenarios.md

por-fixture: ## Regenerate the Python->Solidity reserve attestation fixture
	cd backend && uv run python -m app.tools.por_fixture

security: ## Slither, Semgrep and Gitleaks (each skipped with a notice if not installed)
	@if command -v slither >/dev/null; then cd contracts && slither . --filter-paths "lib/" --fail-medium; else echo "slither not installed - skipped"; fi
	@if command -v semgrep >/dev/null; then semgrep scan --config .semgrep/ --error --metrics off --disable-version-check && infrastructure/scripts/semgrep-rule-selftest.sh; else echo "semgrep not installed - skipped"; fi
	@if command -v gitleaks >/dev/null; then gitleaks git . --config .gitleaks.toml --redact; else echo "gitleaks not installed - skipped"; fi

clean: ## Cleanup: remove containers, volumes, lab images and build artefacts (keeps .env)
	-$(COMPOSE) --profile crosschain down -v --remove-orphans
	-docker image rm rwa-lab/anvil:foundry-v1.10.1 rwa-lab/backend:0.1.0
	rm -rf contracts/out contracts/cache contracts/broadcast .venv backend/.venv .pytest_cache backend/.pytest_cache tools/mermaid-check/node_modules
