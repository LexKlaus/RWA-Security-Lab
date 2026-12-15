# ADR-0004 Local-only environment with defensive guards

- Status: Accepted (2026-12-15)
- Related: TM-043, CTL-33, SR-01

**Context.** The project must never touch public blockchains, production systems or external targets. Lab
contracts are unaudited and Anvil keys are public, so accidental use elsewhere would be harmful.

**Decision.** Defence in depth against misconfiguration:
1. Contracts inherit `LabNetworkGuard`, which reverts deployment on any chain id other than 31337/31338.
2. The backend validates configuration at start-up: RPC and database hosts must be local/Compose service names,
   chain id must be a lab id, environment must be local/ci/test.
3. Compose publishes every port on `127.0.0.1` only; containers run non-root, `no-new-privileges`, capabilities
   dropped, read-only root filesystems where possible.
4. No secret defaults; `.env` is git-ignored; Anvil keys are read from Anvil's log at runtime, never committed.

**Consequences.** These are guard-rails against mistakes, not against a malicious operator who can edit the code.
The readiness endpoint reports `unexpected_chain_id` as a detective signal.
