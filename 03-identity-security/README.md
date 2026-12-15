# Module 03 - On-chain Identity and Compliance

> **Status: Planned for Phase 2.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

Permissioned token on ERC-3643 principles, identity registry, trusted claim issuers, simulated KYC claims, eligibility and transfer restrictions. Synthetic identities only; no PII on-chain.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-007 Transfer to an unverified or ineligible investor
- TM-008 Expired or revoked KYC claim still grants eligibility
- TM-009 Rogue or compromised claim issuer
- TM-010 Unauthorised modification of identity records
- TM-011 Personal data written on-chain
- TM-045 Lost investor wallet strands entitlement

Controls to be implemented here:

- CTL-08 Identity registry with trusted issuers, claim expiry and revocation (status: planned)
- CTL-09 Transfer compliance checks on every balance-changing path (status: planned)
- CTL-10 No personal data on-chain (salted claim references only) (status: planned)
- CTL-37 Governed wallet recovery and forced transfer procedure (status: planned)

Security requirements owned:

- SR-02 Restricted holding
- SR-03 Claim validity
- SR-04 No personal data on-chain
- SR-37 Governed recovery

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
