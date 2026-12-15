# RWA Security Lab - developer commands. Run `make help`.
SHELL := /bin/bash
.DEFAULT_GOAL := help
COMPOSE := docker compose

.PHONY: help bootstrap test test-contracts test-python threat-model diagrams up down smoke security clean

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

security: ## Slither, Semgrep and Gitleaks (each skipped with a notice if not installed)
	@if command -v slither >/dev/null; then cd contracts && slither . --filter-paths "lib/" --fail-medium; else echo "slither not installed - skipped"; fi
	@if command -v semgrep >/dev/null; then semgrep scan --config .semgrep/ --error --metrics off --disable-version-check && infrastructure/scripts/semgrep-rule-selftest.sh; else echo "semgrep not installed - skipped"; fi
	@if command -v gitleaks >/dev/null; then gitleaks git . --config .gitleaks.toml --redact; else echo "gitleaks not installed - skipped"; fi

clean: ## Cleanup: remove containers, volumes, lab images and build artefacts (keeps .env)
	-$(COMPOSE) --profile crosschain down -v --remove-orphans
	-docker image rm rwa-lab/anvil:foundry-v1.10.1 rwa-lab/backend:0.1.0
	rm -rf contracts/out contracts/cache contracts/broadcast .venv backend/.venv .pytest_cache backend/.pytest_cache tools/mermaid-check/node_modules
