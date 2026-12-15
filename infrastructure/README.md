# Infrastructure

| Path | Purpose |
|---|---|
| `anvil/Dockerfile` | Anvil image built from the pinned Foundry release tarball, SHA-256 verified by BuildKit (ADR-0003) |
| `anvil/healthcheck.sh` | Healthcheck: node answers `eth_chainId` with the expected lab chain id |
| `scripts/env-smoke-test.sh` | End-to-end environment checks ENV-E2E-01..05 |

The Compose file is at the repository root (`docker-compose.yml`). All published ports bind to `127.0.0.1`.
