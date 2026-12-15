# ADR-0005 Defer Redis until needed

- Status: Accepted (2026-12-15)

**Context.** The specification lists Redis "if necessary". Phase 1 has no sessions, queues or rate limiting.

**Decision.** Do not run Redis in Phase 1. Re-evaluate in Phase 5 for rate limiting and session revocation; if
added, it will be digest-pinned, bound to the Compose network only, and require a password (`requirepass`).

**Consequences.** Smaller attack surface and fewer moving parts now; Phase 5 may add a service.
