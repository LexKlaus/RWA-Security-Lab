# ADR-0007 ERC-3643 as an educational approximation

- Status: Accepted (2026-12-20, Phase 2). Proposed 2026-12-15.

**Context.** ERC-3643 (T-REX) defines a full suite (token, identity registry, identity registry storage, trusted
issuers registry, claim topics registry, modular compliance) on top of ONCHAINID (ERC-734/735). Implementing the
complete standard is large and not needed to demonstrate the security properties in scope.

**Decision.** Implement the security-relevant principles with simplified interfaces, and say plainly that the
result is **not** a conformant ERC-3643 implementation. Implemented in Phase 2 as `IdentityRegistry`, `Compliance`
and `RWAToken` (`contracts/src/identity`, `contracts/src/token`).

| ERC-3643 element | Lab approximation | Difference that matters |
|---|---|---|
| ONCHAINID identity contract per investor (ERC-734 keys, ERC-735 claims) | A salted 32-byte `identityRef` per investor; wallets point to it | No identity contract, no key management by the investor; the registrar links wallets |
| Claims signed by the issuer, stored on the identity, checked by signature | Trusted issuer writes the claim directly (`issueClaim`), registry stores issuer, expiry, revocation flag and an opaque `claimRef` | Trust comes from `msg.sender` being a trusted issuer, not from a claim signature; signed off-chain claims are a Module 04 topic |
| Identity registry + identity registry storage | One `IdentityRegistry` contract | No storage separation, so no shared registry across tokens |
| Trusted issuers registry + claim topics registry | Issuer topic bitmask and a required-topic list in `IdentityRegistry` | Same effect for the lab's two topics (KYC, eligible investor) |
| Modular compliance with pluggable modules | One `Compliance` contract: identity of both parties, blocked countries, holding limits per wallet and (since Phase 5) per identity | Not pluggable; the identity limit needs a cap of 10 wallets per identity |
| Agent role: freeze, forced transfer, recovery | `setFrozen`, governed `proposeRecovery` / `executeRecovery` with a 2-day delay and separate roles | No partial freeze, no batch functions; governance timelock arrives in Module 05 |
| `canTransfer` checked in `transfer`/`transferFrom` | Checked once in OpenZeppelin v5's `_update`, which mint, burn, transfer and transferFrom all call | Same guarantee with one code path (CTL-09) |

**Consequences.** Smaller, auditable code focused on TM-007..TM-011 and TM-044/045, verified by unit, fuzz,
invariant and mutation tests. Interoperability with real ERC-3643 tooling is not a goal. Validity is evaluated on
use (expiry, revocation and issuer trust take effect on the next transfer), which costs a few storage reads per
transfer and removes the need for clean-up jobs.
