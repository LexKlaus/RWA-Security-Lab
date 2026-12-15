# Module 05 - Smart Contract Access Control and Governance

> **Status: Planned for Phase 3.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

RBAC with the nine lab roles, least privilege, separation of duties, emergency pause, governance timelock, secure upgrade patterns.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-001 Unauthorised minting through a compromised minter key
- TM-018 Single administrator holds all roles
- TM-019 Malicious or faulty contract upgrade
- TM-020 Pause function abused or unavailable
- TM-021 Privileged action without attributable record

Controls to be implemented here:

- CTL-01 On-chain role-based access control (least privilege) (status: planned)
- CTL-02 Separation of duties between privileged roles (status: planned)
- CTL-06 Governance timelock for configuration and upgrades (status: planned)
- CTL-07 Emergency pause with independent pauser and runbook (status: planned)
- CTL-35 Upgrade safety (storage layout checks, minimal upgradeability) (status: planned)
- CTL-41 Mandatory security events for privileged and state-changing contract operations (status: planned)

Security requirements owned:

- SR-05 Least privilege
- SR-06 Separation of duties
- SR-10 Timelocked governance
- SR-11 Emergency pause
- SR-35 Upgrade safety

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
