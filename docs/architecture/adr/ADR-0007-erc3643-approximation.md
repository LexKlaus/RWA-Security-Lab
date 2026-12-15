# ADR-0007 ERC-3643 as an educational approximation

- Status: Proposed (to be confirmed in Phase 2)

**Context.** ERC-3643 (T-REX) defines a full suite (token, identity registry, identity registry storage, trusted
issuers registry, claim topics registry, modular compliance) on top of ONCHAINID (ERC-734/735). Implementing the
complete standard is large and not needed to demonstrate the security properties in scope.

**Decision (proposed).** Implement the security-relevant principles - permissioned transfers checked against an
identity registry, trusted claim issuers, claim topics with expiry and revocation, modular compliance, freeze and
forced transfer under governance - with simplified interfaces. Document clearly that it is **not** a conformant
ERC-3643 implementation and list the differences.

**Consequences.** Smaller, auditable code focused on the lab's threats (TM-007..TM-011). Interoperability with
real ERC-3643 tooling is not a goal.
