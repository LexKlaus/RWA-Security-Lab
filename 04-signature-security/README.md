# Module 04 - Wallet and Transaction Signing Security

> **Status: Planned for Phase 3.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

ECDSA verification, EIP-712 typed data, nonces, expiry, domain separation, simulated multisig approval, transaction content verification; single-sig vs multisig vs MPC vs HSM (simulations labelled).

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-013 Signature replay across transactions, chains or contracts
- TM-014 Approver signs a different transaction than displayed (blind signing)
- TM-015 Insufficient or duplicate approvals counted as quorum
- TM-016 Extraction of signing keys from the signer
- TM-017 Signer used as an oracle to sign arbitrary payloads

Controls to be implemented here:

- CTL-03 Multi-party (M-of-N) approval for privileged operations (status: planned)
- CTL-04 EIP-712 signatures with nonce, expiry and domain separation (status: planned)
- CTL-05 Transaction content verification (what you see is what you sign) (status: planned)
- CTL-36 Key isolation and signer policy engine (status: planned)

Security requirements owned:

- SR-07 Multi-party approval
- SR-08 Signature integrity
- SR-09 Transaction content verification
- SR-36 Key isolation

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
