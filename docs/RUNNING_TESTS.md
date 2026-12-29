# Running the tests

Three ways, from least to most setup. All commands are for **Windows PowerShell** first, with the Linux/macOS (or
Git Bash/WSL) form where it differs. Everything runs locally; nothing talks to a public network except package and
tool downloads.

Before any of them, once per clone:

```powershell
git submodule update --init --recursive   # OpenZeppelin and forge-std, pinned commits
Copy-Item .env.example .env               # then set POSTGRES_PASSWORD in .env (see the comments in the file)
```

## 1. Only Docker Desktop (recommended on Windows)

The `tests` service builds a test-runner image with the pinned Foundry, solc, Python and uv, mounts the repository
and runs every automated suite. Nothing is installed on the PC.

```powershell
docker compose --profile tests run --rm --build tests            # everything (about 2-4 minutes after the first build)
docker compose --profile tests run --rm tests contracts          # only Solidity (forge build + forge test, CI profile)
docker compose --profile tests run --rm tests tools              # threat model, role matrix, storage-layout tool
docker compose --profile tests run --rm tests backend            # backend and Modules 02-09 off-chain tests
docker compose --profile tests run --rm tests crosschain         # Phase 4: two Anvil chains, E2E-P4-01..12, Echidna
```

The database tests use the `postgres` service from the same compose file, which starts automatically. The last
lines print one `PASS`/`FAIL` per suite; the exit code is non-zero if anything failed.

The `crosschain` stage starts its own two Anvil nodes inside the container (chain ids 31337 and 31338), runs the
Phase 4 two-chain end-to-end script and then Echidna in fork mode against the deployed redemption queue (50,000
calls, a few minutes).

The portal tests run while the portal image is built, and the Phase 5 end-to-end checks need only Docker too:

```powershell
docker compose up -d --build --wait          # builds the portal (type check and unit tests) and starts everything
docker compose run --rm portal-e2e           # Phase 5: E2E-P5-01..12 through the portal
docker compose run --rm demo-accounts        # accounts to try the portal yourself: http://127.0.0.1:8080
```

An existing Phase 2-4 database is upgraded at the first start: the `migrate` service encrypts the fictional personal
data and switches on row-level security.

Not included: the repository-hygiene tests (they need `git` inside the container; CI runs them), the Phase 2 and 3
end-to-end scripts (they need the stack's Anvil and a Bash shell, see section 3) and Slither/Semgrep/Gitleaks (CI runs them).

> The backend container that `docker compose up` starts is the API service. It is built without test tools on
> purpose (smaller image, nothing extra in production-like containers), which is why `pytest` is not found there.

## 2. uv on the host (fast for repeated Python runs)

Install uv once (official installer, PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Then, from the repository root:

```powershell
uv sync --frozen; uv run pytest                                   # Module 01, repository hygiene, Module 05 model tests
cd 01-threat-modeling; uv run --project .. python -m tmtool check; cd ..
cd backend; uv sync --frozen; uv run pytest; cd ..                # backend + Modules 02-09 off-chain tests
```

uv downloads the pinned Python 3.13 itself if needed. Database tests are skipped (and reported as skipped) unless
`LAB_TEST_DATABASE_URL` points at a local PostgreSQL, for example with the stack running:

```powershell
$env:LAB_TEST_DATABASE_URL = "postgresql://rwa_lab@localhost:5432/rwa_lab"
$env:PGPASSWORD = "<the POSTGRES_PASSWORD from your .env>"
cd backend; uv run pytest; cd ..
Remove-Item Env:PGPASSWORD, Env:LAB_TEST_DATABASE_URL
```

## 3. Foundry on the host (Solidity, end-to-end scripts)

Foundry publishes Windows binaries; the lab pins **v1.10.1** (`foundry_v1.10.1_win32_amd64.zip` on the Foundry
GitHub release page). With `forge` on the PATH:

```powershell
cd contracts; forge build; forge test; cd ..
```

The end-to-end scripts and the mutation and storage-layout checks are Bash scripts. Run them from **Git Bash** or
**WSL** with Foundry and uv installed there, and the stack up (`docker compose up -d --build --wait`):

```bash
infrastructure/scripts/env-smoke-test.sh       # environment
infrastructure/scripts/phase2-e2e.sh           # Modules 02-03 on Anvil
infrastructure/scripts/phase3-e2e.sh           # Modules 04-05 on Anvil (advances Anvil's clock by 2 days)
infrastructure/scripts/phase4-e2e.sh           # Modules 06-08 on two chains (needs `docker compose --profile crosschain up -d`)
infrastructure/scripts/phase5-e2e.sh           # Module 09 through the portal, plus container credential checks
infrastructure/scripts/zap-passive.sh          # OWASP ZAP passive scan of the local portal (large image download)
infrastructure/scripts/echidna-check.sh        # after phase4-e2e.sh; needs echidna 2.4.0 and solc 0.8.39 on PATH
infrastructure/scripts/mutation-check.sh       # every key control switched off must fail the suite
infrastructure/scripts/storage-layout-check.sh # upgrade safety (CTL-35)
```

Each end-to-end script deploys fresh contracts. Restart Anvil (`docker compose restart anvil`) for an empty chain.

The API control-removal check needs a local PostgreSQL (section 2 shows the variables):

```bash
cd backend && uv run python ../infrastructure/scripts/api-mutation-check.py
```

## What "pass" means

Results reported in [PROGRESS.md](../PROGRESS.md) and the module READMEs come only from executed runs, with raw
output stored under `docs/reports/` and the modules' `evidence/` folders. If your run differs, that difference is a
finding worth recording.
