# RWA Security Lab - developer commands. Run `make help`.
SHELL := /bin/bash
.DEFAULT_GOAL := help
COMPOSE := docker compose

.PHONY: help bootstrap test test-contracts test-python test-docker threat-model diagrams up down smoke e2e-phase2 \
	e2e-phase3 mutation storage-layout approval-fixture smt e2e-phase4 e2e-phase5 test-portal mutation-api zap demo-accounts echidna bridge-fixture db-migrate por-report por-fixture security clean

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

up: ## Start Anvil, PostgreSQL, the API and the portal (requires .env)
	@test -f .env || (echo "Create .env first: cp .env.example .env and set POSTGRES_PASSWORD" && exit 1)
	$(COMPOSE) up -d --build --wait

down: ## Stop containers (keep database volume)
	$(COMPOSE) --profile crosschain --profile tools down

smoke: ## End-to-end environment smoke test (stack must be up)
	infrastructure/scripts/env-smoke-test.sh

e2e-phase2: ## Phase 2 end-to-end run on the local Anvil node (stack must be up; needs Foundry and uv on the host)
	infrastructure/scripts/phase2-e2e.sh

mutation: ## Switch off each key Phase 2-4 control in turn and confirm the Solidity tests fail
	infrastructure/scripts/mutation-check.sh

db-migrate: ## Apply database migrations and load the fictional seed data (`make up` does this too)
	$(COMPOSE) run --rm migrate

por-report: ## Regenerate the Module 02 reconciliation scenario report
	cd backend && uv run python -m app.tools.por_demo > ../02-proof-of-reserve/evidence/reconciliation-scenarios.md

por-fixture: ## Regenerate the Python->Solidity reserve attestation fixture
	cd backend && uv run python -m app.tools.por_fixture

security: ## Slither, Semgrep and Gitleaks (each skipped with a notice if not installed)
	@if command -v slither >/dev/null; then cd contracts && slither . --filter-paths "lib/" --fail-medium; else echo "slither not installed - skipped"; fi
	@if command -v semgrep >/dev/null; then semgrep scan --config .semgrep/ --error --metrics off --disable-version-check && infrastructure/scripts/semgrep-rule-selftest.sh; else echo "semgrep not installed - skipped"; fi
	@if command -v gitleaks >/dev/null; then gitleaks git . --config .gitleaks.toml --redact; else echo "gitleaks not installed - skipped"; fi

test-docker: ## Whole automated test suite inside a container (Windows-friendly; needs only Docker and .env)
	$(COMPOSE) --profile tests run --rm --build tests

e2e-phase3: ## Phase 3 end-to-end run on the local Anvil node (stack must be up; needs Foundry and uv on the host)
	infrastructure/scripts/phase3-e2e.sh

storage-layout: ## Upgrade safety: compare ProgrammeConfig storage layout with the committed snapshot (CTL-35)
	infrastructure/scripts/storage-layout-check.sh

approval-fixture: ## Regenerate the Python->Solidity M-of-N approval fixture
	cd backend && uv run python -m app.tools.approval_fixture

smt: ## Bounded formal check (solc SMTChecker CHC on ApprovalQuorum and RWAToken; needs z3 on PATH; slow)
	infrastructure/scripts/smt-check.sh

e2e-phase4: ## Phase 4 two-chain run (Anvil A on 8545 and B on 8546; needs Foundry and uv on the host)
	infrastructure/scripts/phase4-e2e.sh

demo-accounts: ## Show the fictional portal accounts, their generated passwords and current one-time codes
	$(COMPOSE) run --rm demo-accounts

test-portal: ## Portal type check, build and unit tests (needs Node.js 22.12 or later)
	cd frontend && npm ci --ignore-scripts --no-audit --no-fund && npm run build && npm test

e2e-phase5: ## Phase 5 end-to-end run through the portal (stack must be up; needs only Docker)
	infrastructure/scripts/phase5-e2e.sh

mutation-api: ## Switch off each API control in turn and confirm the Module 09 tests fail (needs LAB_TEST_DATABASE_URL)
	cd backend && uv run python ../infrastructure/scripts/api-mutation-check.py

zap: ## OWASP ZAP passive scan of the local portal and API (stack must be up; downloads the ZAP image)
	infrastructure/scripts/zap-passive.sh

echidna: ## Echidna fork-mode fuzzing of the redemption queue (run e2e-phase4 first; needs echidna 2.4.0 and solc 0.8.39)
	infrastructure/scripts/echidna-check.sh

bridge-fixture: ## Regenerate the Python->Solidity bridge message fixture
	cd backend && uv run python -m app.tools.bridge_fixture

clean: ## Cleanup: remove containers, volumes, lab images and build artefacts (keeps .env)
	-$(COMPOSE) --profile crosschain --profile tools down -v --remove-orphans
	-docker image rm rwa-lab/anvil:foundry-v1.10.1 rwa-lab/backend:0.5.0 rwa-lab/portal:0.5.0 rwa-lab/test-runner:0.2.0
	rm -rf contracts/out contracts/cache contracts/broadcast .venv backend/.venv .pytest_cache backend/.pytest_cache backend/.hypothesis tools/mermaid-check/node_modules frontend/node_modules frontend/dist
