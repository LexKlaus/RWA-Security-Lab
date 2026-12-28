# ADR-0016 Cross-chain settlement: attested lock-and-mint and hash-time-locked DvP

- Status: Accepted (2026-12-28, Phase 4)

**Context.** TM-030..TM-033, TM-042. The lab simulates two chains (Anvil 31337 and 31338). Real bridge designs
range from light clients to multisig attesters; DvP across chains needs either a coordinator or hash-time locks.

**Decision.**

1. **Bridge.** `BridgeEndpoint` in `Lock` mode on chain A escrows the bond token; in `Burn` mode on chain B it
   mints/burns `BridgedRWAToken`. A message is the EIP-712 struct of both chain ids, both endpoints, a
   per-endpoint nonce, sender, recipient and amount; its struct hash is the message id on both chains. The
   destination accepts a message only from its fixed peer, at most `maxPerMessage`, once (`processed[id]`), with
   M-of-N attester signatures (2 of 3, sorted, malleability-checked) over the destination's domain.
2. **Finality and source integrity are off-chain** (CTL-38): each simulated attester reads the source from two RPC
   sources, waits for 3 confirmations, re-derives the id and refuses on disagreement or reorg. The relayer holds no
   key and is untrusted.
3. **Chain B permissioning** is a simple allow-list (`COMPLIANCE_ROLE`) instead of replicating the identity registry
   on chain B; a simplification noted as residual risk.
4. **DvP** uses one `HashTimeLockEscrow` per chain with no admin. The seller locks the bond with the longer
   timeout, the buyer locks cash with a shorter one, the seller's claim reveals the secret. The off-chain
   coordinator (`dvp.py`) refuses plans whose timeout margin is below 6 hours.
5. Cross-chain supply is reconciled from events of both chains (`xchain_reconciliation.py`): locked on A ==
   supply on B + in flight.

**Consequences.** Replays and forgeries fail on-chain regardless of the relayer. The bridge is only as strong as
its attester quorum: 2 colluding attesters can mint on B (bounded by `maxPerMessage`, detected by reconciliation).
HTLC DvP leaves a timing risk (DVP-SC-07) that is managed by policy, not code. A production design would add
rate limits per period, light-client or ZK verification, and replicate investor eligibility on every chain.
