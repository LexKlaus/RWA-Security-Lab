# Business Requirements - RWA Security Lab

Scenario: the fictional **Example Issuer Bank** issues tokens representing claims on fictional government bonds
held by the fictional **Example Custody Trust**. These are requirements for a *simulation*; they describe what the
platform must do so that its security can be studied, not a product for real use.

| ID | Capability | Requirement | Primary actors | Security requirements | Module |
|---|---|---|---|---|---|
| BR-01 | Asset registration | The issuer registers each underlying bond position (fictional identifier, nominal, currency, maturity, custodian reference, document hash). Only registered, eligible positions count as reserves. | Issuer, Custodian | SR-12, SR-14, SR-34 | 02 |
| BR-02 | Investor registration | Investors create an account and bind one or more wallets to a single identity. | Investor | SR-22, SR-23, SR-27 | 03, 09 |
| BR-03 | KYC verification | Investors complete simulated KYC; the outcome arrives from the (simulated) KYC provider by webhook and is reviewed by Compliance. | Investor, Compliance | SR-26, SR-27, SR-04 | 03, 09 |
| BR-04 | Eligibility verification | Eligibility (investor type, jurisdiction, expiry) is expressed as claims from trusted issuers and checked on-chain at transfer time. | Compliance | SR-02, SR-03 | 03 |
| BR-05 | Token issuance | Issuance is requested by the issuer, approved by M-of-N approvers, checked against attested reserves and executed by the signer. | Issuer, Approvers | SR-06, SR-07, SR-09, SR-12 | 04, 05, 07 |
| BR-06 | Token transfer | Investors transfer tokens peer-to-peer only to eligible investors and within holding limits. | Investor | SR-02 | 03 |
| BR-07 | Asset valuation | The oracle operator publishes NAV per token; stale or implausible values are rejected. | Oracle Operator | SR-15, SR-16 | 06 |
| BR-08 | Token redemption | Investors request redemption asynchronously; requests are approved, settled once, and traceable. | Investor, Issuer | SR-17, SR-18, SR-19 | 07 |
| BR-09 | Reserve reconciliation | Token supply is reconciled with eligible reserves at least daily (simulated clock) and after each issuance/redemption; exceptions are flagged. | Custodian, Auditor | SR-12, SR-13, SR-14 | 02 |
| BR-10 | Transaction approval | Privileged operations require multi-party approval with transaction content verification. | Approvers | SR-07, SR-08, SR-09 | 04 |
| BR-11 | Governance | Configuration changes and upgrades go through a timelock; emergency pause is available. | Governance Admin, Pauser | SR-10, SR-11, SR-35 | 05 |
| BR-12 | Cross-chain settlement | Tokens can be moved to a second (simulated) chain and settled delivery-versus-payment. | Issuer, Relayer | SR-20, SR-21, SR-38 | 08 |
| BR-13 | Security monitoring | A dashboard shows supply, reserves, coverage ratio, valuation freshness, pending redemptions, privileged operations and alerts. | Security Operations | SR-30 | 10 |
| BR-14 | Audit logging | Every security-sensitive operation is recorded with actor, action, target, time and transaction id. | Auditor | SR-29 | 10 |
| BR-15 | Organisation isolation | Multiple fictional organisations (e.g. two investor firms) use the platform without seeing each other's data. | Investor firms | SR-23 | 09 |
| BR-16 | Simulation transparency | Every interface and document states that assets and ownership are simulated and have no legal effect. | All | SR-01, SR-34 | all |

## Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Runs entirely on a developer machine with Docker; no cloud or public-chain dependency. |
| NFR-02 | Reproducible: pinned versions, lock files, one-command setup and cleanup. |
| NFR-03 | Every security claim backed by an automated, repeatable test with stored evidence. |
| NFR-04 | Documentation suitable for a professional portfolio: architecture, threat model, risk register, reports. |
| NFR-05 | Educational clarity: each module explains business context, threats, controls and residual risk. |

## Out of scope

Real KYC vendors, real custodians, real money or securities, legal enforceability, production key management,
public testnets/mainnets, and any testing of third-party systems.
