# Architecture Decision Records

Format: context, decision, consequences (lightweight MADR). Status is Accepted, Proposed or Superseded.

| ADR | Title | Status |
|---|---|---|
| [0001](ADR-0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](ADR-0002-monorepo-shared-platform.md) | Monorepo with shared platform code and module directories | Accepted |
| [0003](ADR-0003-toolchain-pinning.md) | Toolchain and dependency pinning | Accepted |
| [0004](ADR-0004-local-only-environment.md) | Local-only environment with defensive guards | Accepted |
| [0005](ADR-0005-defer-redis.md) | Defer Redis until needed | Accepted (answered by 0018) |
| [0006](ADR-0006-threat-model-as-code.md) | Threat model as validated code | Accepted |
| [0007](ADR-0007-erc3643-approximation.md) | ERC-3643 as an educational approximation | Accepted |
| [0008](ADR-0008-reserve-attestation-design.md) | Reserve attestation design | Accepted |
| [0009](ADR-0009-register-of-record.md) | Off-chain register of record | Accepted |
| [0010](ADR-0010-m-of-n-approval-quorum.md) | On-chain M-of-N approval quorum with EIP-712 operations | Accepted |
| [0011](ADR-0011-timelock-governance-and-role-model.md) | Timelocked governance and the lab role model | Accepted |
| [0012](ADR-0012-minimal-upgradeability.md) | Minimal upgradeability | Accepted |
| [0013](ADR-0013-phase4-toolchain-and-echidna-fork-mode.md) | Phase 4 toolchain: stay on Foundry 1.10.1, Echidna in fork mode | Accepted |
| [0014](ADR-0014-nav-oracle-safe-state.md) | NAV oracle: reject or trip, never guess | Accepted |
| [0015](ADR-0015-async-redemption-queue.md) | Asynchronous redemption queue and a separate ERC-4626 vault | Accepted |
| [0016](ADR-0016-bridge-and-dvp-design.md) | Cross-chain settlement: attested lock-and-mint and HTLC DvP | Accepted |
| [0017](ADR-0017-api-security-architecture.md) | API security: server-side sessions, row-level security, file-based secrets | Accepted |
| [0018](ADR-0018-rate-limiting-without-redis.md) | Rate limiting in process memory, still without Redis | Accepted |
| [0019](ADR-0019-foundry-pin-phase-5.md) | Foundry stays on v1.10.1 in Phase 5 | Accepted |
