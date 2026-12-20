# ADR-0009 Off-chain register of record

- Status: Accepted (2026-12-20, Phase 2)

**Context.** TM-044: if the token ledger and the legal ownership register diverge, nobody knows who owns the
(simulated) bond. Some programmes make the chain the register of record; others keep a traditional register and
treat the token as a representation. The lab must pick one and say so (CTL-42, SR-34).

**Decision.** The fictional programme terms name the **issuer's off-chain register as the register of record**.
The token is a representation of a simulated claim (`RWAToken.NOTICE`). The register is updated from on-chain
`Transfer` events by an event-driven synchroniser (`backend/app/services/register_sync.py`) that

- keys every event by (block number, log index) and applies it at most once (`register_events` primary key),
- refuses an event older than the last one applied (a gap means the feed is broken, not that history changed),
- maps wallets to investors and reports unmapped wallets and negative holdings instead of skipping them, and
- aggregates per investor, so a governed wallet recovery is not reported as a break.

Reconciliation compares per-investor on-chain balances and total supply with the register and raises
`HOLDER_REGISTER_BREAK` / `SUPPLY_REGISTER_BREAK`.

**Consequences.** Ownership disputes are resolved off-chain, which matches how regulated securities registers work
today and keeps legal finality out of the smart contract. The cost is a reconciliation process that must run
continuously; in Phase 2 it runs in tests and in the end-to-end script (E2E-P2-09), and a scheduled job with a
persisted event log is planned for Modules 09 and 10 (CTL-42 is therefore `partial`). Chain re-organisations are
out of scope on the local Anvil node and are covered by Module 08 (confirmation depth).
