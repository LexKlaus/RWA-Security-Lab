# Progress - RWA Security Lab

Last updated: 2026-12-29 (Phase 5: Module 09). Rules: only executed tests are reported; raw outputs are linked.

## 1. Phase status

| Phase | Status |
|---|---|
| 1 Architecture and foundation | **Complete**. Merged as PR 1; CI green on GitHub |
| 2 Asset tokenization and identity | **Complete**. Merged as PR 3; CI green (exit criteria AC-01, AC-03, see §3b) |
| 3 Signing and governance | **Complete**. Merged as PR 4 after a passing run on Lex's Windows machine (exit criteria AC-02, AC-04 and the on-chain part of AC-09, see §3c) |
| 4 Asset lifecycle | **Complete**. Merged as PR 5 after a passing run on Lex's Windows machine (exit criteria AC-05, AC-06, AC-07, see §3d) |
| 5 Application security | **Implemented; tested in the sandbox; in review** (exit criterion AC-08 met, see §3e) |
| 6 Monitoring and assessment | Not started |

## 2. Completed tasks (Phase 1)

| # | Task | Output |
|---|---|---|
| 1 | Inspected environment; verified current tool versions against official sources | [IMPLEMENTATION_PLAN.md §1](docs/IMPLEMENTATION_PLAN.md), [ADR-0003](docs/architecture/adr/ADR-0003-toolchain-pinning.md) |
| 2 | Detailed implementation plan | [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) |
| 3 | System architecture (9 Mermaid diagrams: context, layers, trust zones, issuance/transfer sequences, redemption state machine, roles, deployment, dependencies) | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 4 | Business requirements BR-01..16, NFR-01..05 | [business-requirements.md](docs/requirements/business-requirements.md) |
| 5 | Security requirements SR-01..38 (generated, traceable to controls/threats/acceptance criteria) | [SECURITY_REQUIREMENTS.md](SECURITY_REQUIREMENTS.md) |
| 6 | Repository structure (root files, docs tree, 10 module directories, shared contracts/backend) | see [README §3](README.md#3-repository-layout) |
| 7 | Root README, ARCHITECTURE, THREAT_MODEL, ROADMAP, SECURITY, CONTRIBUTING, LICENSE (MIT) | repository root |
| 8 | Seven ADRs | [docs/architecture/adr](docs/architecture/adr/README.md) |
| 9 | Initial risk register (47 risks, MD + CSV) and methodology | [risk-register.md](docs/risk-assessments/risk-register.md), [methodology.md](docs/risk-assessments/methodology.md) |
| 10 | Security control matrix (42 controls, indicative framework mapping) | [security-control-matrix.md](docs/control-matrix/security-control-matrix.md) |
| 11 | Minimal local dev environment: Compose (Anvil 31337, optional Anvil 31338, PostgreSQL 18.7, FastAPI skeleton), checksum-verified Anvil image, smoke-test script, Makefile incl. cleanup | `docker-compose.yml`, `infrastructure/`, `backend/`, `Makefile` |
| 12 | Foundry project with pinned solc 0.8.39 / OZ 5.7.0 / forge-std 1.18.0; `LabNetworkGuard` + tests + deploy script | `contracts/` |
| 13 | CI workflow (contracts, Python + drift + Mermaid, Slither/Semgrep/Gitleaks, Compose smoke test), all actions SHA-pinned | `.github/workflows/ci.yml` |
| 14 | Module 01 implemented and validated: YAML model, JSON Schema, validator (V-01..V-10), generators, 29 tests, README (15 sections), LinkedIn article | [01-threat-modeling](01-threat-modeling/README.md), [article](docs/articles/01-threat-modeling.md) |
| 15 | Project Semgrep rules + positive-control self-test; Gitleaks config; Mermaid syntax checker | `.semgrep/`, `.gitleaks.toml`, `tools/mermaid-check/` |
| 16 | Placeholder READMEs for Modules 02-10 linking their threats, controls and requirements | `02-...` to `10-...` |

## 3. Test results (executed 2026-12-15)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Solidity (ENV-SC-01..05, fuzz 1024 runs in `ci` profile) | `FOUNDRY_PROFILE=ci forge test -vv` | **5 passed, 0 failed** | [forge-test.txt](docs/reports/phase-1-evidence/forge-test.txt) |
| Module 01 (TM-T-01..20) | `pytest 01-threat-modeling/tests` | **29 passed, 0 failed** | [pytest-module01.txt](01-threat-modeling/evidence/pytest-module01.txt) |
| Threat-model drift + rules | `python -m tmtool check` | **valid, no drift** (11 informational W-01 warnings) | [tmtool-check.txt](01-threat-modeling/evidence/tmtool-check.txt) |
| Repository hygiene (REPO-01..11) | `pytest tests` | **33 passed, 0 failed** | [pytest-repo-hygiene.txt](docs/reports/phase-1-evidence/pytest-repo-hygiene.txt) |
| Backend (ENV-BE-01..13) | `cd backend && uv run pytest` | **18 passed, 0 failed**, 1 upstream deprecation warning (Starlette TestClient/httpx) | [pytest-backend.txt](docs/reports/phase-1-evidence/pytest-backend.txt) |
| Environment end-to-end (ENV-E2E-01..05) | `infrastructure/scripts/env-smoke-test.sh` | **5 passed**; chain B (profile `crosschain`) answered chain id 31338 | [env-smoke-test.txt](docs/reports/phase-1-evidence/env-smoke-test.txt) |
| Slither 0.11.6 | `slither . --filter-paths lib/ --fail-medium` | **0 results** (1 contract, 102 detectors; tests/scripts excluded by Slither's Foundry defaults) | [slither.txt](docs/reports/phase-1-evidence/slither.txt) |
| Semgrep 1.189.0 (5 project rules) | `semgrep scan --config .semgrep/ --error` | **0 findings** on 93 files (after fixing 1 true positive, see §5) | [semgrep.txt](docs/reports/phase-1-evidence/semgrep.txt) |
| Semgrep rule self-test (SEC-SG-01) | `infrastructure/scripts/semgrep-rule-selftest.sh` | **Pass** - all 5 rules fire on bad fixtures | [semgrep-rule-selftest.txt](docs/reports/phase-1-evidence/semgrep-rule-selftest.txt) |
| Gitleaks 8.30.1 | `gitleaks git . --config .gitleaks.toml --redact` | **no leaks found** (history of the Phase 1 commit) | [gitleaks.txt](docs/reports/phase-1-evidence/gitleaks.txt) |
| Mermaid syntax (DOC-MM-01) | `make diagrams` | **11 parsed, 0 failed** | [mermaid-check.txt](docs/reports/phase-1-evidence/mermaid-check.txt) |
| Cleanup procedure | `make clean` | **0** lab containers, volumes and images left; build artefacts removed | [cleanup.txt](docs/reports/phase-1-evidence/cleanup.txt) |
| Ruff (root tools, backend) | `ruff check`, `ruff format --check` | clean | - |
| `forge fmt --check` | contracts | clean | - |

**Not executed in Phase 1:** the GitHub Actions workflow itself (no remote), Echidna, SMTChecker, OWASP ZAP,
Burp Suite, Threat Dragon. The backend Docker image was built in the sandbox with a temporary, uncommitted
Dockerfile variant that injected the sandbox proxy CA; the committed Dockerfile is unchanged and expected to build
as-is on a normal machine and in CI, but that exact file was not built here (see §5).

## 3a. Fixes after Phase 1: Windows local setup (2026-12-20)

Problems Lex hit running `docker compose up` on Windows, and what changed:

| Problem | Fix | Tests |
|---|---|---|
| `infrastructure/anvil/healthcheck.sh` arrived with CRLF line endings; the Anvil healthcheck failed with `exec /usr/local/bin/lab-healthcheck: no such file or directory` | `.gitattributes` now lists LF explicitly for `*.sh`, `Dockerfile`, `*.yml`, `*.py`, `*.sol` and other text types; the Anvil image strips CR from the script at build time, so it works however the file reached the build context | REPO-12, REPO-13; Docker check 1 |
| A `POSTGRES_PASSWORD` with URL-special characters (`@ # / : ? %`) broke the URL that Compose built, the CTL-33 guard rejected it, and `GET /health/ready` returned HTTP 500 | Compose passes `LAB_DB_HOST/PORT/NAME/USER/PASSWORD` separately; the backend percent-encodes each part, then runs the built URL through the same guard. `/health/ready` returns a generic HTTP 503 `{"status":"error","checks":{"config":"invalid"}}` on invalid settings and logs only the setting name and guard message, never the value. `.env.example` explains `.env` quoting | ENV-BE-14..16, ENV-BE-20..27, REPO-14; Docker checks 2-4 |
| Found while fixing (genuine): the CTL-33 database guard could be bypassed. libpq honours `?host=`, `?hostaddr=` and `?service=` in a URL over the host before the path, and splits user info at the first `@` while Python splits at the last. `postgresql://u:p@postgres/x?host=db.example.com` passed the old guard and libpq would have connected to `db.example.com` | The guard now requires a `postgresql://` scheme, refuses more than one unencoded `@` and any `#`, and allows only `sslmode`, `connect_timeout`, `application_name` as query parameters | ENV-BE-23, ENV-BE-24 (shows libpq really reads the query-string host) |

Test results (executed 2026-12-20, sandbox):

| Suite | Result | Evidence |
|---|---|---|
| Backend `cd backend && uv run pytest` | **61 passed, 0 failed** (was 18), same upstream deprecation warning | [pytest-backend.txt](docs/reports/windows-setup-fix-evidence/pytest-backend.txt) |
| Repository hygiene `pytest tests` | **42 passed, 0 failed** (was 33) | [pytest-repo-hygiene.txt](docs/reports/windows-setup-fix-evidence/pytest-repo-hygiene.txt) |
| New backend tests against the old `main` code | 31 of the new test cases fail on `main`, as expected | - |
| Module 01 `pytest 01-threat-modeling/tests` | 29 passed (unchanged code, re-run) | - |
| `FOUNDRY_PROFILE=ci forge test` | 5 passed (unchanged code, re-run) | - |
| Docker: CRLF healthcheck old vs new image, Compose with special-character password, `env-smoke-test.sh` (5/5 PASS), old 500 vs new 503 | as described | [docker-e2e.txt](docs/reports/windows-setup-fix-evidence/docker-e2e.txt) |
| Ruff check and format (backend, root tests) | clean | - |

Not executed here: the fix on a real Windows machine (CRLF was simulated by converting the script), Slither,
Semgrep and Gitleaks (left to CI on the pull request). The backend image was again built from a temporary copy
of its Dockerfile that added the sandbox proxy CA; the committed backend Dockerfile is unchanged.

## 3b. Phase 2: Modules 02 (proof of reserve) and 03 (identity and compliance) (2026-12-20)

### What was built

| Area | Output |
|---|---|
| Contracts | `AssetRegistry`, `ReserveVerification` (EIP-712 signed attestations, sequence, monotonic `asOf`, freshness window, Merkle holding proofs), `IdentityRegistry` (salted identity refs, trusted issuers per topic, claim expiry and revocation evaluated on use), `Compliance` (both parties verified, blocked countries, holding limit), `RWAToken` (reserve-gated mint, single `_update` compliance hook, freeze, pause, two-role delayed wallet recovery). All inherit the lab chain guard |
| Off-chain (backend) | Merkle tree compatible with OpenZeppelin `MerkleProof`; EIP-712 signing and off-chain acceptance rules; simulated custodian; independent reconciliation with 18 exception codes; event-driven register of record; simulated KYC provider with salted refs; PostgreSQL schema, migration runner and fictional seed |
| Scenarios and tools | 12 reconciliation scenarios (S02-01..12) with a generated report; Python->Solidity fixture; Anvil end-to-end driver; mutation check; Semgrep rule against string storage (CTL-10) |
| Docs | Module 02 and 03 READMEs (15 sections), two LinkedIn drafts, ADR-0007 accepted, ADR-0008 (attestation design), ADR-0009 (register of record), threat model 0.2.0 regenerated |
| CI | Mutation check in the contracts job; PostgreSQL service so database tests run; Module 02/03 tests linted; Phase 2 end-to-end in the environment job |

### Test results (executed 2026-12-20, cloud sandbox)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Solidity: unit, fuzz (1024 runs), invariants (256 x 32), cross-language | `FOUNDRY_PROFILE=ci forge test` | **69 passed, 0 failed** (was 5) | [forge-test.txt](docs/reports/phase-2-evidence/forge-test.txt) |
| Mutation check (MUT-01..10) | `make mutation` | **10 of 10 mutants killed** | [mutation-check.txt](docs/reports/phase-2-evidence/mutation-check.txt) |
| Backend + Module 02/03 Python, with PostgreSQL 18.7 | `cd backend && uv run pytest` | **117 passed, 0 failed, 0 skipped** (was 61); same upstream deprecation warning | [pytest-backend.txt](docs/reports/phase-2-evidence/pytest-backend.txt) |
| Module 01 + repository hygiene | `uv run pytest` | **75 passed, 0 failed** (was 71) | [pytest-repo.txt](docs/reports/phase-2-evidence/pytest-repo.txt) |
| Threat-model drift + rules | `python -m tmtool check` | valid, no drift (11 W-01 informational warnings) | [tmtool-check.txt](docs/reports/phase-2-evidence/tmtool-check.txt) |
| Reconciliation scenarios | `make por-report` | **12 of 12** matched | [reconciliation-scenarios.md](02-proof-of-reserve/evidence/reconciliation-scenarios.md) |
| End-to-end on local Anvil binary | `infrastructure/scripts/phase2-e2e.sh` | **10 passed, 0 failed** | [e2e-phase2.txt](docs/reports/phase-2-evidence/e2e-phase2.txt) |
| Full Compose stack: readiness, `make db-migrate` (twice), env smoke 5/5, Phase 2 end-to-end 10/10 | see file | **all passed** | [compose-e2e.txt](docs/reports/phase-2-evidence/compose-e2e.txt) |
| Slither 0.11.6 | `slither . --filter-paths lib/ --fail-medium` | **0 High/Medium**; 7 Low `timestamp` (accepted: windows are hours/days) | [slither.txt](docs/reports/phase-2-evidence/slither.txt) |
| Semgrep 1.189.0 (6 project rules) | `semgrep scan --config .semgrep/ --error` | **0 findings** | [semgrep.txt](docs/reports/phase-2-evidence/semgrep.txt) |
| Semgrep rule self-test (SEC-SG-01) | `semgrep-rule-selftest.sh` | **Pass**, incl. new PII rule | [semgrep-rule-selftest.txt](docs/reports/phase-2-evidence/semgrep-rule-selftest.txt) |
| Gitleaks 8.30.1 | `gitleaks git . --config .gitleaks.toml --redact` | **no leaks found** | [gitleaks.txt](docs/reports/phase-2-evidence/gitleaks.txt) |
| Mermaid syntax | `make diagrams` | **13 parsed, 0 failed** | [mermaid-check.txt](docs/reports/phase-2-evidence/mermaid-check.txt) |
| `forge fmt --check`, `ruff check`, `ruff format --check` | contracts, backend, module tests | clean | - |

Control status changes (each backed by the evidence above): CTL-08, CTL-09, CTL-10, CTL-11, CTL-12, CTL-13 ->
**implemented**; CTL-34, CTL-37, CTL-42 -> **partial**. Risk effect: TM-005 now has all its controls implemented
(current residual 3 Low); every other threat keeps its inherent rating because at least one listed control
(usually CTL-29 monitoring) is still planned.

**Not executed in Phase 2:** anything on Lex's Windows machine; Echidna and SMTChecker (Phases 3-4); the backend
image was again built from a temporary copy of its Dockerfile that adds the sandbox proxy CA (the committed
Dockerfile is unchanged); CI on GitHub runs on the pull request.

### Findings during Phase 2 (genuine, not staged)

1. Six negative Solidity tests first failed for the wrong reason: `vm.expectRevert` attached to the signing helper's
   view call instead of `submitAttestation`. Fixed by signing before setting the expectation.
2. Scenario S02-06's expectation wrongly included `QUANTITY_MISMATCH` (the swapped bond had the same quantity). The
   expectation was corrected; the reconciler was right.
3. An invariant sanity assertion failed on runs where random calls revoked every investor first; replaced by an
   explicit sanity test, invariants unchanged.
4. Compliance reason codes depend on check order (receiver first), which changed one test's expectation and is
   documented for support staff.
5. Scenario S02-07: consistent price inflation passes every cryptographic check and is caught only by independent
   valuation. This is the module's key lesson (TM-006).
6. Anvil mines reverting transactions sent with `eth_sendTransaction`, so the end-to-end driver simulates each call
   first to read the revert reason.
7. Gitleaks (history mode) flagged two evidence files: the deploy output line `LAB_TOKEN=0x...` matched the generic
   API-key rule because of the word TOKEN. It was a public contract address, not a secret. Rather than add an
   allowlist, the variable was renamed `LAB_RWA_CONTRACT` and the unpushed commits were rebuilt, so the history
   scans clean without suppressions.
8. CI's Semgrep job (first run on the pull request) flagged `docs/reports/phase-2-evidence/pytest-backend.txt`: the
   verbose pytest log quotes the public-RPC URL that test ENV-BE-02 feeds to the guard to prove it is rejected. My
   local scan had run before that log was regenerated. The rule now excludes `docs/reports/**` (raw logs), like it
   already excluded test files.

## 3c. Phase 3: Modules 04 (signature security) and 05 (access control and governance) (2026-12-21)

### What was built

| Area | Output |
|---|---|
| Contracts | `ApprovalQuorum` (EIP-712 `Operation` over target, calldata hash, requester, nonce, deadline; 2-of-3; sorted distinct signers; low-s; requester/approver disjoint; target allow-list; membership only via itself), `SeparationOfDuties` (conflicting-role refusal on grant, 8 pairs in `RWAToken`), `ProgrammeConfig` (the only UUPS contract), `Issued`/`Redeemed` events naming the actor; governed deployment where an OpenZeppelin `TimelockController` (2 days) holds every admin role, the quorum is its only proposer/canceller and holds `MINTER_ROLE`, and the deployer keeps nothing |
| Off-chain (backend) | Python EIP-712 encoding matching the contract (cross-language fixture); simulated HSM signer with allow-list, limits, deadline bounds, no-equivocation, calldata decoding incl. nested timelock calls, no generic signing API, key only in a closure; maker-checker approval workflow; role audit against `role-matrix.yaml` |
| Model and tools | `05-access-control/role-matrix.yaml` (9 lab roles, 43 privileged functions); storage-layout checker and committed snapshot; SMTChecker script; mutation check extended to MUT-21; Phase 3 Anvil end-to-end driver |
| Test runner | `infrastructure/test-runner` image and compose profile `tests`: the whole suite with only Docker on the host (Windows), see [docs/RUNNING_TESTS.md](docs/RUNNING_TESTS.md) |
| Docs | Module 04 and 05 READMEs (15 sections), two LinkedIn drafts, ADR-0010..0012, emergency-pause runbook, threat model 0.3.0 |
| CI | Storage-layout check in the contracts job; Module 04/05 tests linted; Phase 3 end-to-end in the environment job |

### Test results (executed 2026-12-21, cloud sandbox)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Solidity: unit, fuzz (1024 runs), invariants (256 x 32), role matrix, cross-language | `FOUNDRY_PROFILE=ci forge test` | **134 passed, 0 failed** (was 69) | [forge-test.txt](docs/reports/phase-3-evidence/forge-test.txt) |
| Role matrix on-chain (RBAC-SC-01) | part of the above | 43 privileged functions x 17 actors = **731 calls**, all as expected | same |
| Mutation check (MUT-01..21) | `make mutation` | **21 of 21 mutants killed** (11 new) | [mutation-check.txt](docs/reports/phase-3-evidence/mutation-check.txt) |
| Backend + Module 02-05 Python, with PostgreSQL 18.7 | `cd backend && uv run pytest` | **154 passed, 0 failed, 0 skipped** (was 117) | [pytest-backend.txt](docs/reports/phase-3-evidence/pytest-backend.txt) |
| Module 01, Module 05 model tests, repository hygiene | `uv run pytest` | **135 passed, 0 failed** (was 75) | [pytest-repo.txt](docs/reports/phase-3-evidence/pytest-repo.txt) |
| Threat-model drift + rules | `python -m tmtool check` | valid, no drift (W-01 informational warnings only) | [tmtool-check.txt](docs/reports/phase-3-evidence/tmtool-check.txt) |
| Storage-layout check (UPG-LAYOUT-01..03) | `make storage-layout` | **3 of 3 pass** (bad V2 rejected with 5 problems) | [storage-layout.txt](docs/reports/phase-3-evidence/storage-layout.txt) |
| Phase 3 end-to-end on local Anvil | `infrastructure/scripts/phase3-e2e.sh` | **10 passed, 0 failed** | [e2e-phase3.txt](docs/reports/phase-3-evidence/e2e-phase3.txt) |
| Phase 2 end-to-end regression (same Anvil, before Phase 3, as in CI) | `infrastructure/scripts/phase2-e2e.sh` | **10 passed, 0 failed** | [e2e-phase2-regression.txt](docs/reports/phase-3-evidence/e2e-phase2-regression.txt) |
| Docker test runner, all suites | `docker run ... test-runner all` (see file) | contracts 134, tools 85, backend 154: **all PASS** | [test-runner-docker.txt](docs/reports/phase-3-evidence/test-runner-docker.txt) |
| Docker test runner through compose (postgres service, `PGPASSWORD`) | `docker compose --profile tests run --rm tests backend` | **154 passed** | [test-runner-compose.txt](docs/reports/phase-3-evidence/test-runner-compose.txt) |
| SMTChecker (CHC) on ApprovalQuorum and RWAToken | `make smt` | ApprovalQuorum (SMT-01): **no counterexample**; 13 loop-counter and array-index items unproved within 20 s per query (403 s). RWAToken (SMT-02): **no counterexample**; 35 items unproved, mostly array/bytes indexing inside inherited OpenZeppelin code (1190 s). No property was proved violated; unproved is not proved safe | [smtchecker.txt](docs/reports/phase-3-evidence/smtchecker.txt) |
| Slither 0.11.6 | `slither . --filter-paths lib/ --fail-medium` | **0 High/Medium**; 12 Low/informational (timestamp, assembly, costly-loop, low-level-calls), triaged below | [slither.txt](docs/reports/phase-3-evidence/slither.txt) |
| Semgrep 1.189.0 (6 project rules) | `semgrep scan --config .semgrep/ --error` | **0 findings** (187 tracked files) | [semgrep.txt](docs/reports/phase-3-evidence/semgrep.txt) |
| Semgrep rule self-test (SEC-SG-01) | `semgrep-rule-selftest.sh` | **Pass** (all 6 rules fire on bad fixtures) | [semgrep-rule-selftest.txt](docs/reports/phase-3-evidence/semgrep-rule-selftest.txt) |
| Gitleaks 8.30.1 | `gitleaks git . --config .gitleaks.toml --redact` | **no leaks found** (13 commits) | [gitleaks.txt](docs/reports/phase-3-evidence/gitleaks.txt) |
| Mermaid syntax | `make diagrams` | **15 parsed, 0 failed** | [mermaid-check.txt](docs/reports/phase-3-evidence/mermaid-check.txt) |
| `forge fmt --check`, `ruff check`, `ruff format --check` | contracts, backend, module tests | clean | - |

Slither triage: `timestamp` (deadlines and delays are hours to days; accepted), `assembly` and `low-level-calls`
(the quorum forwards a call and bubbles its revert data; intended), `costly-loop` (approver/requester list edits,
bounded by `MAX_APPROVERS` = 16).

Control status changes (each backed by the evidence above): CTL-01, CTL-02, CTL-03, CTL-04, CTL-05, CTL-06, CTL-07,
CTL-35 -> **implemented**; CTL-37 partial -> **implemented** (recovery, signer rotation and freshness window now need
quorum + timelock); CTL-36 and CTL-41 -> **partial** (key isolation is simulated; event consumption waits for the
Module 10 monitor). Risk effect: no further threat reaches its target residual yet, because each still lists a
planned control (mostly CTL-28/CTL-29 audit log and monitoring).

Exit criteria: **AC-02** (only authorised roles can perform privileged operations: RBAC-SC-01/02, GOV-SC-01..09,
INV-06, E2E-P3-09), **AC-04** (invalid signatures and duplicate approvals are rejected: SIG-SC-02..15, F1..F3,
SIG-SC-N1..N5, APR-PY-02/03, E2E-P3-05/06), **AC-09, on-chain part** (security-sensitive contract operations emit
attributable events: RBAC-SC-01, SIG-SC-01, E2E-P3-10; the off-chain audit log and monitor follow in Module 10).

**Not executed in Phase 3:** anything on Lex's Windows machine; the test-runner image was built from a temporary copy
of its Dockerfile that adds the sandbox proxy CA (the committed Dockerfile is unchanged and has not been built
as-is); the full Compose stack with the API container (Phase 2 evidence still applies; the API did not change);
Echidna (Phase 4); CI on GitHub runs on the pull request.

### Findings during Phase 3 (genuine, not staged)

1. **Separation of duties broke our own Phase 2 deployment script**: it gave one account both `MINTER_ROLE` and
   `BURNER_ROLE`. The script now takes a separate burner; the Phase 2 end-to-end run passes again.
2. **Slither could not analyse `ReentrancyGuardTransient`** (no IR for transient storage) and flagged the ignored
   ECDSA error detail as `unused-return` (Medium), failing the gate. The quorum now uses `ReentrancyGuard` and
   reports `InvalidSignature(index, reason, detail)`.
3. **The end-to-end driver had a race** (since Phase 2): it read the receipt straight after `eth_sendTransaction`;
   Anvil sometimes answers before the block is sealed, so the receipt was `null` and the run crashed. It showed up
   when running Phase 2 and Phase 3 back to back on one node, as CI does. The driver now waits (bounded) for the
   receipt.
4. **Three Module 05 tests failed for the wrong reason**: a role constant read inside `vm.expectRevert(...)` after
   `vm.prank` consumed the prank. In two upgrade tests `vm.expectEmit` matched the timelock's own `CallSalt` event
   instead of the target's. Both fixed so the tests check what they claim.
5. **A bad upgrade is silent**: a V2 that inserts one variable upgrades without error and then reports a wrong coupon
   and maturity (UPG-SC-07). Only the storage-layout check (UPG-LAYOUT-03) catches it.
6. **Mermaid rejected a `;` inside a sequence-diagram message** in the Module 04 README (it is a statement separator).
7. **SMTChecker through forge did not work**: `model_checker.contracts` with project-relative paths gave "Requested
   source does not exist". The check now calls solc directly (`infrastructure/scripts/smt-check.sh`).

## 3d. Phase 4: Modules 06 (oracle), 07 (vault and redemption) and 08 (cross-chain settlement) (2026-12-28)

### What was built

| Area | Output |
|---|---|
| Contracts | `NavOracle` (sequence, freshness, bounds, deviation circuit breaker, explicit decimals via `Decimals`, non-reverting `tryPrice` safe state, governed reset with a confirmed NAV); `RedemptionQueue` (ERC-7540-style request/approve/claim with escrow, unique ids, cash reservation, daily cap, round-down payout); `TreasuryVault` (ERC-4626 with a decimals offset) and a naive vault for the donation attack; `LabCash` (fictional tokenized cash); `BridgeEndpoint` (lock or burn mode, EIP-712 messages bound to both chains and endpoints, 2-of-3 attesters, replay set, per-message cap, pause), `BridgedRWAToken` (allow-listed representation on chain B), `HashTimeLockEscrow` (DvP leg per chain); `DeployLifecycle` script for both chains |
| Off-chain (backend) | NAV publisher with second-source check and escalation; event-sourced redemption ledger; simulated bridge attesters (3 confirmations, two RPC sources, reorg re-check, sign once) and a keyless relayer; cross-chain supply reconciliation; DvP coordinator (timeout margin, reveal window); Python EIP-712 bridge encoding checked against Solidity |
| Fuzzing | Foundry invariant suite INV-07..13 (redemption accounting and cross-chain conservation); Echidna 2.4.0 properties ECH-01..07 in fork mode against the deployed system (ADR-0013) |
| Model and tools | `role-matrix.yaml` 0.4.0 extended to both chains (RBAC-SC-03: 26 functions x 20 actors); mutation check extended to MUT-36; two-chain end-to-end driver; Docker test runner stage `crosschain` (two Anvil nodes and Echidna inside the container) |
| Docs | Module 06, 07, 08 READMEs (15 sections), three LinkedIn drafts, ADR-0013..0016, threat model 0.4.0 |
| CI | Module 06-08 Python tests linted and run in the backend job (the contracts job runs the new Solidity suites) |

### Test results (executed 2026-12-28, cloud sandbox)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Solidity: unit, fuzz, invariants (64 x 32), role matrices, cross-language | `forge test` | **211 passed, 0 failed** (was 134; 77 new in 9 suites) | [forge-test.txt](docs/reports/phase-4-evidence/forge-test.txt) |
| Lifecycle invariants INV-07..13 | part of the above | all 7 held, 2,048 calls, 0 reverts; sanity test confirms the handler pays, prices and bridges | same |
| Role matrix on both chains (RBAC-SC-03) | part of the above | 26 privileged functions x 20 actors = **520 calls**, all as expected | same |
| Mutation check (MUT-01..36) | `make mutation` | **36 of 36 mutants killed** (15 new) | [mutation-check.txt](docs/reports/phase-4-evidence/mutation-check.txt) |
| Backend + Module 02-08 Python | `cd backend && uv run pytest` | **189 passed, 5 skipped** (the PostgreSQL tests; no database in this run; 40 new) | [pytest-backend.txt](docs/reports/phase-4-evidence/pytest-backend.txt) |
| Module 01, Module 05 model tests, repository hygiene | `uv run pytest` | **161 passed, 0 failed** (was 135) | [pytest-repo.txt](docs/reports/phase-4-evidence/pytest-repo.txt) |
| Threat-model drift + rules | `python -m tmtool check` | valid, no drift | - |
| Phase 4 two-chain end-to-end on two local Anvil nodes | `make e2e-phase4` | **12 passed, 0 failed** | [e2e-phase4.txt](docs/reports/phase-4-evidence/e2e-phase4.txt) |
| Echidna 2.4.0, fork mode on the deployed redemption queue | `make echidna` | **7 of 7 properties hold**, 50,000 calls. ECH-07 (bridge escrow equals locked) only guards the deployed state: the harness has no bridge actions, so it cannot change during the run; bridge conservation is tested by INV-11..13 and E2E-P4-08..11. | [echidna.txt](docs/reports/phase-4-evidence/echidna.txt) |
| Echidna sanity variant (expected failures) | harness with 3 extra properties, 5,000 calls | the fuzzer did pay claims, publish NAVs and reset the breaker (all 3 sanity properties falsified); ECH-01..07 still held | [echidna-sanity.txt](docs/reports/phase-4-evidence/echidna-sanity.txt) |
| Docker test runner, `crosschain` stage, no network | `docker run --network none ... test-runner:0.2.0 crosschain` | E2E 12/12, Echidna 7/7 at 50,000 calls: **PASS** | [docker-crosschain.txt](docs/reports/phase-4-evidence/docker-crosschain.txt) |
| Slither 0.11.6 | `slither . --filter-paths lib/ --fail-medium` | **0 High/Medium**; 24 Low/informational, triaged below | [slither.txt](docs/reports/phase-4-evidence/slither.txt) |
| Semgrep 1.189.0 (6 project rules) | `semgrep scan --config .semgrep/ --error` | **0 findings** (230 tracked files); rule self-test SEC-SG-01 passes | [semgrep.txt](docs/reports/phase-4-evidence/semgrep.txt) |
| Gitleaks 8.30.1 | `gitleaks git . --config .gitleaks.toml --redact` | **no leaks found** (16 commits) | [gitleaks.txt](docs/reports/phase-4-evidence/gitleaks.txt) |
| `forge fmt --check`, `ruff check`, `ruff format --check` | contracts, backend, module tests | clean | - |

Slither triage: `timestamp` (NAV staleness, redemption day, HTLC timeouts are hours to days; accepted), `assembly`
and `low-level-calls` (unchanged from Phase 3), `costly-loop` (attester set edits, bounded by `MAX_ATTESTERS`),
`missing-inheritance` (`IMintBurn` is a minimal interface the endpoint calls; tokens implement it structurally),
`unindexed-event-address-parameters` (`PeerSet` is emitted once per endpoint).

Control status changes (each backed by the evidence above): CTL-14, CTL-15, CTL-16, CTL-17, CTL-18, CTL-19, CTL-20,
CTL-39 -> **implemented**; CTL-38 -> **partial** (attesters check depth and two RPC sources; alerting waits for
Module 10). Risk effect: TM-024, TM-027, TM-030 and TM-031 reach their target residual rating (with TM-005, five of
47 threats now at target); see [THREAT_MODEL.md](THREAT_MODEL.md) and the
[risk register](docs/risk-assessments/risk-register.md).

Exit criteria: **AC-05** (untrustworthy oracle data triggers protective controls: ORA-SC-*, NAV-PY-*, INV-10,
ECH-04/06, E2E-P4-02, 04, 05, 06), **AC-06** (redemptions are not settled more than once: RED-SC-*, INV-07..09,
ECH-01..05, RED-PY-*, E2E-P4-03, 07), **AC-07** (cross-chain settlement preserves accounting: BRG-SC-*, BRG-X-*,
INV-11..13, XRC-PY-*, DVP-SC-*, E2E-P4-08..12).

**On Lex's Windows machine (2026-12-28, commit e97b7c8):** `docker compose --profile tests run --rm --build tests`
passed all four stages: contracts 211, tools 105, backend 194 (including the 5 PostgreSQL tests), crosschain E2E 12/12
and Echidna 7/7 at 50,000 calls.

**Not executed in Phase 4:** SMTChecker on the new contracts; the repository-hygiene tests, mutation check and static
analysis ran only in the sandbox and CI (the sandbox test-runner image was built from a temporary Dockerfile copy adding
the proxy CA; Lex's PC built the committed Dockerfile as-is).

### Findings during Phase 4 (genuine, not staged)

1. **Echidna could not deploy the lab contracts at all**: its EVM reports a fixed chain id, and every contract refuses
   chains other than 31337/31338 (CTL-33). Rather than weaken the guard, Echidna fuzzes the deployed system in fork
   mode (ADR-0013).
2. **Our own vault documentation over-claimed**: with the decimals offset the victim is fully protected, but the
   attacker loses only about half of the donated amount, not all of it (VLT-SC-02 now asserts the measured figure).
3. **Governance delay versus oracle staleness**: the 2-day timelock is longer than the 1-day staleness window, so a
   breaker reset with a NAV dated at proposal time could never succeed. The reset now dates the confirmed NAV at
   execution (ADR-0014).
4. **A reorg is invisible to a relayer that caches observations**; only re-checking the block hash at signing time
   stops attesters signing a message that no longer exists (E2E-P4-10).
5. **DvP safety is a timing policy**: DVP-SC-07 shows correct escrow contracts and a losing buyer when the timeouts are
   in the wrong order; the coordinator's margin check is the control.
6. **Echidna's clock starts on its own**: in fork mode the first NAV looked stale and the fuzzer never reached a
   payout until the harness moved time to the deployed state. The sanity variant (expected failures) now proves the
   fuzzer exercises payouts, NAV updates and breaker resets.
7. **`forge fmt` broke a mutant**: reformatting moved a statement onto several lines, so MUT-22 no longer applied and
   the script reported it (a second, identical check in the reset function made the first fix ambiguous too). The anchor
   now includes the preceding line, and the full mutation run was repeated: 36 of 36 killed.

## 3e. Phase 5: Module 09 (web and API security) and the per-identity holding limit (2026-12-29)

### What was built

| Area | Output |
|---|---|
| API | 29 endpoints under `/api/v1` for investors, firm administrators, issuer, compliance, custodian and auditor. Server-side sessions, simulated MFA as a step-up, CSRF and origin checks, declared function access, signed KYC webhook, rate limits, account lock, two-person rule for asset records, wallet binding by signature |
| Database | Migrations 0002 and 0003: row-level security on nine tables, restricted role `rwa_app`, hash-chained audit log, AES-256-GCM encryption of personal data including rows from earlier phases |
| Portal | React, TypeScript, ethers.js and Tailwind CSS; one view per role; strict content security policy; served by unprivileged nginx on the same origin as the API |
| Stack | `secrets-init` generates secrets into a volume, `migrate` is the only user of the owner account, tools `demo-accounts` and `portal-e2e` |
| Contracts | Holding limit per identity across all its wallets (at most 10), with exemptions for programme contracts |
| Checks | API control-removal check, ZAP passive scan script, three Semgrep rules, tests REPO-15..17, Phase 5 end-to-end script, CI job for the portal |
| Docs | Module 09 README and article, ADR-0017..0019, threat model 0.5.0 |

### Test results (executed 2026-12-29, cloud sandbox)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Module 09 API tests on PostgreSQL 18.7 | `pytest 09-web-api-security/tests` | **153 passed, 0 failed** | [pytest-module09.txt](docs/reports/phase-5-evidence/pytest-module09.txt) |
| Backend and Modules 02-09 together, including the database tests | `cd backend && uv run pytest` | **347 passed, 0 failed** (includes the 153) | [pytest-backend.txt](docs/reports/phase-5-evidence/pytest-backend.txt) |
| Portal unit tests | `npm test` | **15 passed, 0 failed** | [portal-tests.txt](docs/reports/phase-5-evidence/portal-tests.txt) |
| Module 01, Module 05 model tests, repository hygiene | `uv run pytest` | **168 passed, 0 failed** | [pytest-repo.txt](docs/reports/phase-5-evidence/pytest-repo.txt) |
| Solidity, CI profile | `FOUNDRY_PROFILE=ci forge test` | **218 passed, 0 failed** (was 211) | [forge-test.txt](docs/reports/phase-5-evidence/forge-test.txt) |
| Phase 5 end to end through the portal | `make e2e-phase5` | **15 passed, 0 failed** | [e2e-phase5.txt](docs/reports/phase-5-evidence/e2e-phase5.txt) |
| Browser run (Chromium, 6 accounts) | Playwright script, not part of the repository | all steps completed; session cookie not readable by script; no content-policy error | [browser-walkthrough.txt](docs/reports/phase-5-evidence/browser-walkthrough.txt) |
| OWASP ZAP 2.17.1, passive only | `make zap` | **0 high, medium or low**; 3 informational alert types | [zap-passive.txt](docs/reports/phase-5-evidence/zap-passive.txt) |
| API control-removal check | `make mutation-api` | **24 of 24 killed**; the first run missed one, see finding 1 | [api-mutation-check.txt](docs/reports/phase-5-evidence/api-mutation-check.txt) |
| Contract mutation check (MUT-01..39) | `make mutation`, three shards | **39 of 39 killed** (3 new) | [mutation-check.txt](docs/reports/phase-5-evidence/mutation-check.txt) |
| Regression: end-to-end runs of Phases 2, 3 and 4 | `phase2-e2e.sh`, `phase3-e2e.sh`, `phase4-e2e.sh` | **10/10, 10/10, 12/12** | [2](docs/reports/phase-5-evidence/e2e-phase2-regression.txt), [3](docs/reports/phase-5-evidence/e2e-phase3-regression.txt), [4](docs/reports/phase-5-evidence/e2e-phase4-regression.txt) |
| Regression: Echidna 2.4.0 | `make echidna` | **7 of 7 properties hold**, 20,000 calls (50,000 in Phase 4) | [echidna-regression.txt](docs/reports/phase-5-evidence/echidna-regression.txt) |
| Environment smoke test | `make smoke` | **5 passed** | [env-smoke-test.txt](docs/reports/phase-5-evidence/env-smoke-test.txt) |
| Storage layout | `make storage-layout` | unchanged | [storage-layout.txt](docs/reports/phase-5-evidence/storage-layout.txt) |
| Slither 0.11.6 | `--fail-medium` | **0 High/Medium**; 24 Low/informational, same detectors as in Phase 4 | [slither.txt](docs/reports/phase-5-evidence/slither.txt) |
| Semgrep 1.189.0 (9 project rules, 3 new) | `semgrep scan --config .semgrep/ --error` | **0 findings**; rule self-test passes | [semgrep.txt](docs/reports/phase-5-evidence/semgrep.txt) |
| Gitleaks 8.30.1 | full history | **no leaks found** | [gitleaks.txt](docs/reports/phase-5-evidence/gitleaks.txt) |
| `npm audit` | locked portal dependencies | **0 known vulnerabilities** | [npm-audit.txt](docs/reports/phase-5-evidence/npm-audit.txt) |

Control status changes: CTL-21, CTL-22, CTL-23, CTL-24, CTL-25, CTL-26 and CTL-34 -> **implemented**; CTL-28 and CTL-40 ->
**partial**. Risk effect: TM-006 and TM-037 reach their target rating (seven of 47 threats now at target).

Exit criterion **AC-08** (investor and organisation records remain isolated): API-AUTHZ-04..08, API-RLS-01..06,
E2E-P5-04, 05, 14, and the mutants API-MUT-15..17.

**Not executed in Phase 5:** the manual Burp Suite review (needs a person; checklist in Module 09, section 9); the Docker
test runner; SMTChecker on the changed contracts; any run on Lex's Windows machine. The sandbox built the images
from temporary Dockerfile copies that add the proxy certificate; CI builds the committed files.

### Findings during Phase 5 (genuine, not staged)

1. **A missing test, found by removing controls.** Removing the check that refuses sign-in to a disabled account broke no
   test. The control itself worked; the test now exists (API-AUTH-14).
2. **Default error handling leaks personal data**: the framework repeats rejected input in its answers, and an unhandled
   exception would have logged SQL parameters. Both are replaced by generic messages.
3. **A correct password must not reset the failure counter**, or one-time codes can be guessed without a lock.
4. **A hash chain does not protect its end**: deleting the newest audit entries is not detected (API-AUD-06). The anchor
   belongs to Phase 6.
5. **The identity limit needed a cap on wallets.** Adding up the wallets of an identity is a loop; without a cap, many
   linked wallets could make every transfer to that identity too expensive.
6. **Two checks were wrong, not the product** (a public key id of the base image reported as a secret; a Semgrep rule that
   matched a comment), and one evidence file mixed the output of two runs. The checks were corrected and the run repeated.

## 4. Outstanding tasks

| Task | Phase |
|---|---|
| Export the threat model to OWASP Threat Dragon JSON | 2 |
| Second-reviewer challenge of risk ratings | 2 |
| Run Phase 2 on Lex's Windows machine (`docker compose up`, `make db-migrate`, end-to-end from Git Bash or WSL) | 2 (follow-up) |
| Manual Burp Suite review of the local portal (checklist in Module 09, section 9) | 5 (follow-up, needs a person) |
| Run Phase 5 on Lex's Windows machine | 5 (follow-up) |
| Anchor the head hash of the audit log on the local chain (CTL-28, CTL-40 rest) | 6 |
| Retention rule for KYC data; password change and user administration | 6 or later |
| Bridge rate limit per period and an automated refund path for stuck messages | 6 or later |
| SMTChecker on the Phase 4 contracts | 6 |
| Echidna harness: add bridge actions so ECH-07 is exercised (today it only checks the deployed state) | 6 |
| Monitor that consumes the security events and watches the timelock queue (CTL-29, CTL-41 rest) | 6 |
| Scheduled role audit after every role change (cross-contract SoD is detective) | 6 |
| Scheduled register sync with persisted event cursor (CTL-42 rest) | 6 |
| SBOM (CycloneDX) generation | 6 (earlier if a repository is available) |
| Re-evaluate OpenZeppelin 5.7.0 vs npm `latest` tag (5.6.1) at each phase gate (2026-12-20: GitHub latest release still v5.7.0, npm `latest` 5.6.1, `next` 5.8.0-rc.0 - kept 5.7.0; 2026-12-21 and 2026-12-28: npm dist-tags unchanged (`latest` 5.6.1, `dev` 5.7.0, `next` 5.8.0-rc.0) - kept 5.7.0) | every phase |
| Upgrade Foundry to v1.11.0 or later at the start of Phase 6 (ADR-0019) | 6 |

## 5. Blockers and environment notes

| Item | Impact | Handling |
|---|---|---|
| No GitHub repository attached (Phase 1 only) | Resolved: repository attached, PR 1 and PR 2 merged with CI green | - |
| `binaries.soliditylang.org` blocked in the sandbox | forge cannot auto-download solc | Installed the official 0.8.39 static binary from the GitHub release into `~/.svm`; on normal machines forge downloads it automatically |
| `ghcr.io` blob host blocked in the sandbox | Upstream Foundry image cannot be pulled here | Built own Anvil image from the GitHub release tarball with BuildKit checksum verification (also a supply-chain improvement, ADR-0003) |
| Container builds have no network in the sandbox except via the agent proxy | `pip install uv` inside the backend image fails here | Built once with a temporary, uncommitted copy that added the proxy CA, to verify `uv.lock` installs and the image runs |
| `semgrep.dev` blocked | Registry rulesets unavailable; version check slows scans | Project rules in `.semgrep/`; `--disable-version-check`. Registry rulesets (e.g. `p/python`, `p/secrets`) to be added in CI where reachable |
| Docker daemon not running at start | - | Started `dockerd` manually in the sandbox |

Findings caught by the lab's own controls during Phase 1 (genuine, not staged):

1. Threat-model schema caught 26 YAML errors (unquoted commas splitting fields).
2. YAML turned ISO control `8.20` into `8.2`; schema now requires strings (test TM-T-14).
3. Validator rules found 12 modelling gaps; fixed with 2 new threats and 4 new controls.
4. Mermaid checker found a parse error in the issuance sequence diagram; fixed.
5. Semgrep flagged the public-RPC fixture inside the committed self-test script; the fixture is now assembled at runtime.
6. REPO-09 flagged the fake key literal in the same script; now generated at runtime.
7. Gitleaks (directory mode) correctly flagged the git-ignored local `.env` containing the generated database password; git-history mode is the authoritative CI check.

## 6. Architecture decisions

| ADR | Decision |
|---|---|
| 0001 | Record decisions as ADRs |
| 0002 | Monorepo: shared `contracts/` and `backend/`; modules hold docs, scenarios, tests, evidence |
| 0003 | Pin everything: Foundry 1.10.1 (SHA-256), solc 0.8.39, OZ v5.7.0 and forge-std v1.18.0 (commits), uv.lock, image digests, action SHAs |
| 0004 | Local-only environment with guards (chain-id guard, local-only config validation, loopback ports, no default secrets) |
| 0005 | Redis deferred to Phase 5 (answered by 0018) |
| 0006 | Threat model as validated code; Threat Dragon export planned |
| 0007 | ERC-3643 as an educational approximation (accepted in Phase 2, differences listed) |
| 0008 | Reserve attestation design: EIP-712, permissionless relay, sequence + freshness, double-hashed Merkle leaves, total checked off-chain |
| 0009 | Off-chain register of record, event-driven sync |
| 0010 | M-of-N approval quorum: EIP-712 `Operation`, per-requester nonces, sorted signers, requester/approver disjoint |
| 0011 | Timelock governance and role model: `TimelockController` holds every admin role, quorum is sole proposer/canceller, open executor, independent pauser |
| 0012 | Minimal upgradeability: only `ProgrammeConfig` is UUPS; core contracts immutable; storage-layout snapshot check |
| 0013 | Phase 4 toolchain: stay on Foundry 1.10.1; Echidna 2.4.0 in fork mode against the deployed system (chain-id guard kept) |
| 0014 | NAV oracle safe state: refuse bad updates, trip a breaker on large moves, non-reverting `tryPrice`, governed reset |
| 0015 | Asynchronous redemption queue (ERC-7540 style) instead of instant vault redemption |
| 0016 | Attested lock-and-mint bridge (2-of-3, EIP-712) and HTLC DvP with an off-chain timing policy |
| 0017 | API security: server-side sessions, row-level security, file-based secrets, one origin |
| 0018 | Rate limiting in process memory; still no Redis |
| 0019 | Foundry stays on 1.10.1 in Phase 5; upgrade at the start of Phase 6 |

## 7. Phase log

| Date | Phase | Summary |
|---|---|---|
| 2026-12-15 | 1 | Foundation, architecture, threat model (Module 01), local environment and CI definition completed |
| 2026-12-20 | 1 (fix) | Windows local setup: LF line endings, special-character database passwords, generic 503 on invalid settings, CTL-33 URL-guard bypass closed |
| 2026-12-20 | 2 | Modules 02 and 03: reserve attestation and reserve-gated issuance, reconciliation, register of record, identity registry and compliance; 6 controls implemented, 3 partial |
| 2026-12-21 | 3 | Modules 04 and 05: EIP-712 2-of-3 approval quorum, simulated HSM signer with content verification, timelock governance, separation of duties, pause, minimal upgradeability; 9 controls implemented (incl. CTL-37 completed), 2 partial |
| 2026-12-28 | 3 | Merged as PR 4 after the full Docker test suite passed on Lex's Windows machine |
| 2026-12-28 | 4 | Modules 06, 07 and 08: NAV oracle with circuit breaker, asynchronous redemption queue, ERC-4626 vault defence, attested two-chain bridge, HTLC DvP, Echidna; 8 controls implemented, 1 partial |
| 2026-12-28 | 4 | Merged as PR 5 after the full Docker test suite passed on Lex's Windows machine |
| 2026-12-29 | 5 | Module 09: portal and API with sessions, simulated MFA, tenant isolation in the database, signed webhooks, encrypted KYC data and audit chain; holding limit per identity; 7 controls implemented, 2 partial |
