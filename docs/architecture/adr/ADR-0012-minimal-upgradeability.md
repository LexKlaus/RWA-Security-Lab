# ADR-0012 Minimal upgradeability

- Status: Accepted (2026-12-21, Phase 3)

**Context.** TM-019 (malicious or faulty upgrade). Upgradeability lets bugs be fixed but also lets an attacker who
controls the upgrade key replace all logic, and a careless upgrade can corrupt storage.

**Decision.** The token, registries, compliance, reserve verification, quorum and timelock are **not upgradeable**.
Only `ProgrammeConfig` (programme terms and investor notices) uses UUPS behind an ERC-1967 proxy, to teach the
pattern: constructor `_disableInitializers()`, one-time `initialize` with the lab chain guard, `_authorizeUpgrade`
restricted to the timelock, storage append-only and checked against a committed snapshot
(`contracts/storage-layouts/`, `infrastructure/scripts/storage-layout-check.sh`). Migration of the non-upgradeable
contracts, if ever needed, is a governed redeploy plus register reconciliation (ADR-0009).

**Consequences.** Most of the attack surface for TM-019 does not exist. The layout checker is a teaching subset of
OpenZeppelin's upgrades plugin (no struct-member or gap analysis); a production project should use the plugin or
an equivalent audited tool.
