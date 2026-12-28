# ADR-0014 NAV oracle: reject or trip, never guess

- Status: Accepted (2026-12-28, Phase 4)

**Context.** TM-022..TM-025: a stale, manipulated, wrongly scaled or missing NAV can price redemptions wrongly.
A tokenized fund NAV is published by an operator (fund administrator), not a market feed. Options were a
Chainlink-style aggregator interface, a multi-source median on-chain, or a single governed publisher with strict
checks.

**Decision.** `NavOracle` accepts one publisher (`ORACLE_OPERATOR_ROLE`) and checks every update on-chain:
sequential round, not future-dated, newer than the last, not older than `maxStaleness`, at most 18 decimals
(normalised to 18 through `Decimals.rescale`), inside governed bounds. A move larger than `maxDeviationBps` does
**not** revert: it trips a circuit breaker, emits `CircuitBreakerTripped` and is not stored. Consumers call
`tryPrice()`, which never reverts and returns a reason (`NO_PRICE`, `STALE`, `BREAKER_TRIPPED`); the redemption
queue simply leaves requests Pending (the documented safe state, CTL-15). Only governance (quorum + 2-day
timelock) can reset the breaker, with a confirmed NAV that is itself bounds-checked. Because the confirmed NAV
must be fresh when the reset executes, it is dated at execution time when scheduled. The second source (the
fund administrator's NAV) is compared off-chain by the publisher (`nav_publisher.prepare`), which escalates
instead of publishing a large move.

**Consequences.** A wrong NAV can never be used silently, but a genuine large move also stops redemptions until
people confirm it; that availability cost is intended. There is no on-chain fallback price: a fallback that can be
used automatically is another oracle to attack. The single publisher is a trust assumption mitigated by bounds,
the breaker, the off-chain second source and monitoring (Module 10).
