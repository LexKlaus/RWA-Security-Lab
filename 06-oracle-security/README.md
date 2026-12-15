# Module 06 - Oracle and Asset Valuation Security

> **Status: Planned for Phase 4.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

Mock NAV oracle, freshness and integrity checks, decimal normalisation, valuation bounds, circuit breakers, fallback and documented safe state.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-022 Stale NAV used for issuance or redemption pricing
- TM-023 Manipulated or erroneous valuation update
- TM-024 Decimal or unit mismatch in valuation
- TM-025 Oracle unavailability halts operations without a safe state

Controls to be implemented here:

- CTL-14 Oracle freshness, bounds, deviation circuit breaker and decimal normalisation (status: planned)
- CTL-15 Documented safe state and fallback when valuation is untrusted (status: planned)

Security requirements owned:

- SR-15 Trusted valuation or safe state
- SR-16 Decimal normalisation

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
