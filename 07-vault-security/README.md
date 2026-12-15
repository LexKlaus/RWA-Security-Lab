# Module 07 - Tokenized Vault and Redemption Security

> **Status: Planned for Phase 4.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

ERC-4626 concepts, ERC-7540 asynchronous redemption concepts, issuance and burning, request lifecycle, liquidity limits, unit/fuzz/invariant tests.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-026 Redemption settled twice
- TM-027 Share price manipulation through donation or rounding
- TM-028 Redemption run exceeding available liquidity
- TM-029 Pending redemption requests not traceable

Controls to be implemented here:

- CTL-16 Redemption request state machine with unique request ids (status: planned)
- CTL-17 Liquidity limits and redemption caps (status: planned)
- CTL-18 Accounting invariants verified by fuzz and invariant tests (status: planned)

Security requirements owned:

- SR-17 Single settlement
- SR-18 Liquidity limits
- SR-19 Accounting invariants

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
