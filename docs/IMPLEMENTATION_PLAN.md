# Implementation Plan - RWA Security Lab

Version 0.1.0 (2026-12-15). Companion to [ROADMAP.md](../ROADMAP.md) (what and when) - this document explains
*how* the work is organised, the engineering rules, and the quality gates.

## 1. Starting point (inspected 2026-12-15)

| Item | Finding |
|---|---|
| Repository | None existed; created locally from scratch. No GitHub remote attached yet. |
| OS / CPU | Linux x86_64, 4 cores, no GPU |
| Docker | Engine 29.9.3, Compose v5.7.1 (daemon had to be started manually in the sandbox) |
| Python / uv | 3.13.18 / 0.11.32 |
| Node / npm | 22.23.5 / 10.9.9 (frontend work starts Phase 5) |
| Foundry | Not installed; installed v1.10.1 from the official GitHub release tarball |
| solc | Not installed; 0.8.39 static binary from the official GitHub release (the default download host `binaries.soliditylang.org` is blocked in this sandbox) |
| Network | Allow-listed egress only; `ghcr.io` blob host blocked (affects the upstream Foundry image, see ADR-0003) |

## 2. Guiding principles

1. **Threat model first.** Every module starts from threats (TM-xxx) and requirements (SR-xx) in the
   machine-readable model; code exists to implement a control (CTL-xx) and tests exist to prove it.
2. **Evidence over claims.** A control is `implemented` only when a test that exercises it has been executed and
   its output stored. "Actual results" sections are filled only from executed runs.
3. **Shared platform, independent modules.** One `contracts/` project and one `backend/` service; modules add
   documentation, scenarios and tests (ADR-0002).
4. **Local by default.** Nothing talks to public chains, real providers or external targets (ADR-0004).
5. **Pinned and verifiable.** Exact versions, lock files with hashes, image digests, action SHAs (ADR-0003).

## 3. Work breakdown

| WBS | Work package | Phase | Outputs | Verification |
|---|---|---|---|---|
| 1.1 | Environment inspection and tool verification | 1 | Version table (this doc, ADR-0003) | Commands recorded in PROGRESS.md |
| 1.2 | Requirements | 1 | BR-01..16, SR-01..38 | SR traceability tests (TM-T-06) |
| 1.3 | Architecture | 1 | ARCHITECTURE.md, ADRs | TB coverage test (TM-T-17) |
| 1.4 | Threat model (Module 01) | 1 | Model YAML, generated register/matrix/catalogue | TM-T-01..20 |
| 1.5 | Dev environment | 1 | Compose, Anvil image, backend skeleton | ENV-SC, ENV-BE, ENV-E2E tests |
| 1.6 | CI | 1 | `.github/workflows/ci.yml` | Run locally; first GitHub run when remote exists |
| 2.x | Modules 02-03 | 2 | Contracts, Merkle tooling, identity/compliance | Unit, fuzz, negative tests |
| 3.x | Modules 04-05 | 3 | EIP-712, approvals, signer policy, roles, timelock | Role matrix, replay tests |
| 4.x | Modules 06-08 | 4 | Oracle, vault, cross-chain | Invariant + Echidna |
| 5.x | Module 09 + frontend | 5 | API, portals | API regression suite, ZAP passive (local) |
| 6.x | Module 10 | 6 | Monitoring, reports, articles | Full assessment run |

## 4. Shared code layout (target)

```
contracts/src/
  common/      LabNetworkGuard, errors, roles constants
  token/       RWAToken (ERC-20 + compliance hook)
  identity/    IdentityRegistry, ClaimIssuerRegistry, Compliance
  reserves/    AssetRegistry, ReserveVerification
  oracle/      NavOracleAdapter
  vault/       RWAVault (ERC-4626 + async redeem)
  governance/  RoleManager, timelock wiring, pause
  crosschain/  SettlementEndpoint, DvPEscrow
backend/app/
  core/        config, security, audit, errors
  services/    asset_registry, custodian, identity, kyc, valuation, reconciliation, approval, signer, monitor
  api/         routers per portal
  crypto/      merkle, eip712 helpers (shared with Module 02/04 tooling)
```

## 5. Module directory template

```
NN-module-name/
  README.md        15 mandatory sections (see Module 01)
  scenarios/       attack/defence scenarios that drive the tests
  tests/           module-specific tests (import shared code; no copies)
  evidence/        captured outputs of executed test runs (dated)
```

## 6. Test strategy

| Level | Tooling | Naming |
|---|---|---|
| Solidity unit / negative | forge test | `test_<ID>_<behaviour>` |
| Fuzz / invariant | forge fuzz + invariant, Echidna (Phase 4) | `testFuzz_`, `invariant_` |
| Formal (bounded) | solc SMTChecker on selected contracts (Phase 3+) | documented per module |
| Python unit / API regression | pytest | `test_<ID>_<behaviour>` |
| Static analysis | Slither, Semgrep | CI job; triage notes in module evidence |
| Secrets | Gitleaks | CI job + `make security` |
| Environment | `infrastructure/scripts/env-smoke-test.sh` | `ENV-E2E-xx` |
| Model consistency | tmtool | `TM-T-xx` |

Test IDs in test names map to the test-case tables in module READMEs, so evidence can be traced both ways.

## 7. Quality gates (every phase)

1. `make test` passes locally; CI green once a remote exists.
2. `python -m tmtool check` passes (no drift, no rule violations).
3. Slither: no unexplained High/Medium findings; each accepted finding triaged in module evidence.
4. Gitleaks: zero findings.
5. Control status changes backed by evidence paths.
6. PROGRESS.md updated with executed commands and raw results.

## 8. Risks to the plan

| Risk | Mitigation |
|---|---|
| Scope is large for a single portfolio project | Strict phase gates; each phase delivers a usable increment |
| ERC-3643 / ERC-7540 full compliance is heavy | Declare "educational approximation" explicitly; implement the security-relevant subset |
| Tool versions move quickly | Pin, record verification date, upgrade deliberately via ADR |
| Simulated HSM/MPC may be mistaken for real custody | Label as simulation everywhere (AS-04) |
| Sandbox network restrictions differ from a developer laptop | Dockerfiles use official release hosts; sandbox-only workarounds are documented, not committed |
