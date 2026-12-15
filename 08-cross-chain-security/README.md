# Module 08 - Cross-chain Settlement Security

> **Status: Planned for Phase 4.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

Two isolated local chains, lock-and-mint and burn-and-mint, message validation and unique ids, finality modelling, DvP settlement. No public bridges.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-030 Replayed or duplicated cross-chain settlement message
- TM-031 Forged cross-chain message from an unauthorised relayer
- TM-032 Settlement acted on before source-chain finality
- TM-033 Partial DvP settlement leaves one leg executed

Controls to be implemented here:

- CTL-19 Cross-chain message authentication, unique ids and replay protection (status: planned)
- CTL-20 Finality threshold and cross-chain supply reconciliation (status: planned)
- CTL-38 Event confirmation depth and RPC cross-checking (status: planned)
- CTL-39 Atomic DvP settlement with escrow and timeout (status: planned)

Security requirements owned:

- SR-20 Message authenticity and uniqueness
- SR-21 Supply conservation
- SR-38 Event data integrity

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
