# Module 09 - Off-chain Web and API Security

> **Status: Planned for Phase 5.** This module is not implemented yet. Nothing below is a test result.
> See [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md).

## Scope

Investor portal and admin API: authentication, sessions, simulated MFA, object/function-level authorisation, tenant isolation, webhook verification, validation, rate limiting, secrets, KYC data protection, audit logging; mapped to OWASP API Top 10 and ASVS.

## Threat model linkage (from Module 01)

Threats to be validated in this module:

- TM-012 Forged KYC provider webhook
- TM-034 Broken object-level authorisation exposes another investor's holdings or KYC data
- TM-035 Investor reaches administrative functions
- TM-036 Session hijacking or credential stuffing
- TM-037 API resource exhaustion
- TM-046 KYC documents exposed in transit or over-collected
- TM-047 SQL injection or over-privileged database access

Controls to be implemented here:

- CTL-21 Strong authentication, MFA (simulated) and session expiry (status: planned)
- CTL-22 Object-level and function-level authorisation with tenant isolation (status: planned)
- CTL-23 Input validation and schema enforcement (status: planned)
- CTL-24 Rate limiting and resource quotas (status: planned)
- CTL-25 Webhook signature verification with timestamp and replay window (status: planned)
- CTL-26 KYC data protection (encryption, minimisation, masking in logs and responses) (status: planned)

Security requirements owned:

- SR-22 Authentication and sessions
- SR-23 Authorisation and isolation
- SR-24 Input validation
- SR-25 Rate limiting
- SR-26 Webhook authenticity
- SR-27 KYC data protection

## Planned README structure

When implemented, this README will follow the 15-section structure used in [Module 01](../01-threat-modeling/README.md): executive summary, business context, technical background, system architecture, security threats, security assumptions, security controls, test environment, security test cases, expected results, actual results, residual risks, financial institution implications, references, LinkedIn article draft.
