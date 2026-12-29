# RWA Security Lab

An educational, portfolio-grade security laboratory for **Real-World Asset (RWA) tokenization**. It simulates a
financial institution issuing tokenized government bonds and shows, with repeatable automated tests, how to
secure the full lifecycle: asset registration, KYC, issuance, transfer, valuation, redemption, reserve
reconciliation, cross-chain settlement and security monitoring.

> **Simulation and legal notice.** Everything in this repository is fictional and runs locally. "Example Issuer
> Bank", "Example Custody Trust", all investors, bonds, prices, keys and transactions are synthetic. Tokens in the
> lab represent *simulated* claims and confer **no legal ownership** of anything. The code is unaudited and must
> not be deployed to any public network; contracts refuse to deploy outside the lab chain ids 31337/31338.

## 1. What this lab demonstrates

| Theme | Where |
|---|---|
| RWA security architecture and trust boundaries | [ARCHITECTURE.md](ARCHITECTURE.md), Module 01 |
| Threat modeling (STRIDE) as validated code | [THREAT_MODEL.md](THREAT_MODEL.md), [`01-threat-modeling`](01-threat-modeling/) |
| Proof of reserve and Merkle attestations | Module 02 |
| On-chain identity and compliance (ERC-3643 principles) | Module 03 |
| Wallet and signature security (EIP-712, multisig, MPC/HSM concepts) | Module 04 |
| Access control, separation of duties, timelocked governance | Module 05 |
| Oracle and NAV integrity, circuit breakers | Module 06 |
| Vault and asynchronous redemption (ERC-4626 / ERC-7540 concepts) | Module 07 |
| Cross-chain settlement and DvP | Module 08 |
| Web and API security (OWASP API Top 10, ASVS) | Module 09 |
| End-to-end assessment, monitoring and reporting | Module 10 |

## 2. Status

**Phase 5 - Application security: implemented and tested in the sandbox, in review** (Phases 1-4 complete). See
[PROGRESS.md](PROGRESS.md) for exactly what was built and which tests were executed. Module 10 is designed in the
threat model and roadmap but **not yet implemented**.

| Module | Status |
|---|---|
| 01 Threat modeling | Implemented and validated (machine-readable model, 10 consistency rules, generated register and matrix) |
| 02 Proof of reserve | Implemented: signed EIP-712 Merkle attestations, reserve-gated mint, independent reconciliation, register of record ([README](02-proof-of-reserve/README.md)) |
| 03 Identity and compliance | Implemented: identity registry, trusted issuers, claim expiry/revocation, compliance on every path, governed recovery ([README](03-identity-security/README.md)) |
| 04 Signature security | Implemented: EIP-712 2-of-3 approval quorum, simulated HSM signer with policy and content verification, naive-verifier exploits ([README](04-signature-security/README.md)) |
| 05 Access control and governance | Implemented: role matrix tested function by function, separation of duties, 2-day timelock, emergency pause, minimal upgradeability with storage-layout check ([README](05-access-control/README.md)) |
| 06 Oracle and valuation | Implemented: NAV oracle with freshness, bounds, deviation circuit breaker, explicit decimals, safe state and governed reset; two-source publisher ([README](06-oracle-security/README.md)) |
| 07 Vault and redemption | Implemented: asynchronous redemption queue with escrow, liquidity limits and round-down payout; ERC-4626 inflation defence; invariants and Echidna ([README](07-vault-security/README.md)) |
| 08 Cross-chain settlement | Implemented: two local chains, attested lock-and-mint bridge with replay protection, finality and reorg checks, supply reconciliation, HTLC DvP ([README](08-cross-chain-security/README.md)) |
| 09 Web and API security | Implemented: investor and staff portals, sessions with simulated MFA, row-level tenant isolation, signed webhooks, encrypted KYC data, audit log ([README](09-web-api-security/README.md)) |
| 10 | Planned - see [ROADMAP.md](ROADMAP.md) |

## 3. Repository layout

```
.
├── README.md  ARCHITECTURE.md  THREAT_MODEL.md  SECURITY_REQUIREMENTS.md  ROADMAP.md  PROGRESS.md
├── SECURITY.md  CONTRIBUTING.md  LICENSE  Makefile  docker-compose.yml  .env.example
├── .github/workflows/        CI: tests, threat-model drift check, Slither, Semgrep, Gitleaks
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   ├── architecture/adr/     Architecture Decision Records
│   ├── requirements/         Business requirements
│   ├── threat-models/        Pointer to Module 01 artefacts
│   ├── risk-assessments/     Risk methodology and generated risk register (MD + CSV)
│   ├── control-matrix/       Generated security control matrix with framework mapping
│   ├── articles/             LinkedIn article drafts, one per module
│   ├── reports/              Assessment reports (Module 10)
│   └── references/           Standards and sources
├── contracts/                Shared Foundry project (src, test, script; OZ + forge-std submodules)
├── backend/                  Shared FastAPI service and off-chain tooling (health, guard, Merkle/attestation, reconciliation, identity)
├── frontend/                 React/TypeScript portals
├── infrastructure/           Anvil image, environment smoke test
├── monitoring/               Security monitoring (Phase 6)
├── tests/                    Repository-wide hygiene tests
└── 01-threat-modeling/ ... 10-assessment-framework/   One directory per lab module
```

Shared code lives once in `contracts/` and `backend/`; module directories hold documentation, scenarios,
module-specific tests and evidence (ADR-0002).

## 4. Quick start

### Prerequisites

| Tool | Version used and verified in Phase 1 |
|---|---|
| Docker Engine / Compose plugin | 29.x / v5.x (any recent Compose v2+ should work) |
| Foundry (forge, cast, anvil) | 1.10.1 (`foundryup --install v1.10.1`) |
| Python + uv | 3.13 + uv 0.11.x |
| git | with submodule support |

```bash
git clone --recurse-submodules <this-repo> && cd RWA-Security-Lab
cp .env.example .env                       # then set POSTGRES_PASSWORD (e.g. openssl rand -base64 24)
make bootstrap                             # uv sync for tools and backend
make test                                  # forge tests + threat-model tests + backend tests + hygiene tests
make up                                    # docker compose up -d --build (Anvil, PostgreSQL, API, portal)
make demo-accounts                         # fictional portal accounts with one-time codes
make smoke                                 # end-to-end environment checks ENV-E2E-01..05
```

Then open the portal at <http://127.0.0.1:8080> and sign in with a demo account (the passwords are generated on your
machine at the first start). The API docs are at <http://127.0.0.1:8000/docs>. The Anvil RPC is at `http://127.0.0.1:8545`.

On Windows, `make` targets and the `infrastructure/scripts/*.sh` scripts need a bash shell (Git Bash or WSL);
`docker compose`, `forge test` and `uv run pytest` work directly in PowerShell.

Optional second chain for Module 08: `docker compose --profile crosschain up -d` (chain id 31338 on port 8546).

### Common commands

| Command | Purpose |
|---|---|
| `make threat-model` | Validate the threat model and regenerate register, matrix, requirements and diagrams |
| `make test-contracts` / `make test-python` | Run only Solidity or only Python tests |
| `make security` | Slither, Semgrep (local rules) and Gitleaks, if installed |
| `make demo-accounts` | Show the fictional portal accounts, passwords and current one-time codes (PowerShell: `docker compose run --rm demo-accounts`) |
| `make db-migrate` | Apply the database migrations and load the fictional seed (`make up` does this too) |
| `make e2e-phase2` | Phase 2 end-to-end run on the local Anvil node: E2E-P2-01..10 (stack up; Foundry and uv on the host) |
| `make test-docker` | Whole automated test suite in a container: needs only Docker and `.env` (Windows-friendly, see [docs/RUNNING_TESTS.md](docs/RUNNING_TESTS.md)) |
| `make e2e-phase3` | Phase 3 end-to-end run: role audit, M-of-N mint, replay, pause and timelocked unpause, event trail (stack up) |
| `make e2e-phase4` | Phase 4 two-chain run: NAV, redemption, breaker, bridge, reorg, reconciliation, DvP (Anvil A and B up) |
| `make e2e-phase5` | Phase 5 run through the portal: isolation, step-up, webhook, audit, container credentials (stack up; only Docker) |
| `make mutation-api` | Switch off each API control in turn and confirm the Module 09 tests fail |
| `make zap` | OWASP ZAP passive scan of the local portal and API |
| `make echidna` | Echidna fork-mode fuzzing of the deployed redemption queue (after `make e2e-phase4`) |
| `make storage-layout` | Compare the upgradeable contract's storage layout with the committed snapshot |
| `make mutation` | Switch off each key control (Phases 2-4) in turn and confirm the Solidity tests fail |
| `make por-report` | Regenerate the Module 02 reconciliation scenario report |
| `make down` | Stop containers (keeps database volume) |
| `make clean` | **Cleanup:** stop containers, delete volumes and lab images, remove build artefacts |

### Cleanup procedure

```bash
make clean
# equivalent to:
docker compose --profile crosschain --profile tools down -v --remove-orphans
docker image rm rwa-lab/anvil:foundry-v1.10.1 rwa-lab/backend:0.5.0 rwa-lab/portal:0.5.0 rwa-lab/test-runner:0.2.0
rm -rf contracts/out contracts/cache contracts/broadcast .venv backend/.venv frontend/node_modules frontend/dist
```

Your `.env` is not deleted by `make clean`; remove it manually if you want no local secrets left behind.

## 5. Security of the lab itself

- All services bind to `127.0.0.1`; nothing is exposed to the network.
- No credential has a default; Compose refuses to start without `POSTGRES_PASSWORD`.
- API secrets and demo passwords are generated on first start into Docker volumes; they are never in the repository.
- Anvil keys are public test keys and are never written to the repository; scripts read them from Anvil's own log at runtime.
- Toolchain, libraries, images and CI actions are pinned (versions, commits, digests, SHA-256) - see ADR-0003.
- Security testing is restricted to this local environment and synthetic accounts. Do not point any tool in this
  repository at systems you do not own. See [SECURITY.md](SECURITY.md).

## 6. Acceptance criteria

The completed project (all phases) must demonstrate, with repeatable automated tests:

| ID | Criterion | Module(s) |
|---|---|---|
| AC-01 | Only authorised investors can hold and transfer restricted tokens | 03 |
| AC-02 | Only authorised roles can perform privileged operations | 05 |
| AC-03 | Token issuance is reconciled against simulated eligible asset reserves | 02, 07 |
| AC-04 | Invalid signatures and duplicate approvals are rejected | 04 |
| AC-05 | Untrustworthy oracle data triggers protective controls | 06 |
| AC-06 | Redemption requests are not settled more than once | 07 |
| AC-07 | Simulated cross-chain transactions preserve asset accounting | 08 |
| AC-08 | Investor and organisation records remain isolated | 09 |
| AC-09 | Security-sensitive operations produce audit evidence | 05, 10 |
| AC-10 | Security controls are supported by repeatable automated tests | all |

Requirements tracing these criteria to controls and threats: [SECURITY_REQUIREMENTS.md](SECURITY_REQUIREMENTS.md).

## 7. Documentation map

| Document | Content |
|---|---|
| [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Detailed plan, work breakdown and quality gates |
| [docs/requirements/business-requirements.md](docs/requirements/business-requirements.md) | Business requirements BR-01..BR-16 |
| [SECURITY_REQUIREMENTS.md](SECURITY_REQUIREMENTS.md) | Security requirements SR-01..SR-38 (generated, traceable) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Architecture, trust boundaries, data flows, roles, deployment |
| [THREAT_MODEL.md](THREAT_MODEL.md) | Threat model summary |
| [docs/risk-assessments/risk-register.md](docs/risk-assessments/risk-register.md) | Risk register |
| [docs/control-matrix/security-control-matrix.md](docs/control-matrix/security-control-matrix.md) | Control matrix and framework mapping |
| [ROADMAP.md](ROADMAP.md) | Phases, deliverables and exit criteria |
| [PROGRESS.md](PROGRESS.md) | Completed/outstanding tasks, executed test results, blockers, decisions |

## 8. Licence

MIT - see [LICENSE](LICENSE). Third-party libraries keep their own licences (OpenZeppelin Contracts: MIT;
forge-std: MIT/Apache-2.0).
