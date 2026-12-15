# ADR-0002 Monorepo with shared platform code and module directories

- Status: Accepted (2026-12-15)

**Context.** The lab has ten modules that must be independently documented yet reuse one platform. Copying code
per module would create divergent, untested variants - itself a security risk.

**Decision.** One repository. Shared Solidity in `contracts/` (single Foundry project), shared Python in `backend/`.
Module directories `NN-*` contain README, scenarios, module-specific tests and evidence; they import shared code.
Module-specific tooling that is not reused (e.g. `01-threat-modeling/tmtool`) stays in the module.

**Consequences.** + Single compiler/library version; one CI. + A fix lands everywhere. - Module tests depend on the
shared code's API, so breaking changes need coordinated updates.
