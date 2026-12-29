# Infrastructure

| Path | Purpose |
|---|---|
| `anvil/Dockerfile` | Anvil image built from the pinned Foundry release tarball, SHA-256 verified by BuildKit (ADR-0003) |
| `anvil/healthcheck.sh` | Healthcheck: node answers `eth_chainId` with the expected lab chain id |
| `scripts/env-smoke-test.sh` | End-to-end environment checks ENV-E2E-01..05 |
| `scripts/phase2-e2e.sh` .. `phase5-e2e.sh` | End-to-end run of each phase |
| `scripts/mutation-check.sh`, `scripts/api-mutation-check.py` | Switch off one control at a time; the contract or API tests must fail |
| `scripts/zap-passive.sh` | OWASP ZAP passive scan, fixed to the local Compose network |
| `scripts/echidna-check.sh`, `smt-check.sh`, `storage-layout-check.sh`, `semgrep-rule-selftest.sh` | Fuzzing, formal check, upgrade safety, rule self-test |
| `test-runner/` | Image that runs the automated suite with Docker only |

The Compose file is at the repository root (`docker-compose.yml`). All published ports bind to `127.0.0.1`.
