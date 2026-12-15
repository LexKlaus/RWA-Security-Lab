<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Asset Inventory and Stakeholders

## Assets

Security needs are given as C/I/A/O = confidentiality / integrity / availability / ownership-record integrity (H, M, L).

| Asset | Name | Type | Classification | Criticality | C/I/A/O | Owner | Locations | Threats |
|---|---|---|---|---|---|---|---|---|
| A-LEGAL-ENTITLEMENT | Legal ownership entitlement | legal record | Restricted | Critical | M/H/M/H | Issuer (Example Issuer Bank) | LEGAL-REGISTER | 2 |
| A-TOKEN-LEDGER | On-chain token balances and supply | on-chain state | Public | Critical | L/H/H/H | Issuer (Example Issuer Bank) | CT-TOKEN, CT-VAULT, CT-SETTLEMENT | 17 |
| A-CUSTODY-RECORDS | Custodian holdings of simulated bonds | off-chain record | Confidential | Critical | M/H/M/H | Custodian (Example Custody Trust) | EXT-CUSTODY-FEED, SVC-CUSTODIAN, SVC-ASSET-REGISTRY | 4 |
| A-RESERVE-ATTESTATION | Reserve Merkle roots and attestations | cryptographic attestation | Public | High | L/H/M/H | Custodian (Example Custody Trust) | SVC-RECON, CT-RESERVE | 4 |
| A-PRIVILEGED-KEYS | Privileged signing keys (issuer, minter, oracle, governance) | cryptographic key | Restricted | Critical | H/H/H/H | Issuer (Example Issuer Bank) | SVC-SIGNER | 6 |
| A-CONTRACT-AUTHORITY | Contract code, roles and upgrade authority | on-chain configuration | Public | Critical | L/H/H/H | Governance Administrator | CT-GOVERNANCE, CT-TOKEN, CT-VAULT | 4 |
| A-INVESTOR-PII | Investor personal data and KYC documents (synthetic) | personal data | Restricted | High | H/M/M/L | Investors (synthetic professional investors) | SVC-KYC, SVC-IDENTITY, DS-POSTGRES | 4 |
| A-KYC-CLAIMS | KYC and eligibility claims (hashes, expiry, issuer) | attestation | Internal | High | M/H/M/M | Compliance Officer | SVC-KYC, CT-IDENTITY-REGISTRY | 5 |
| A-VALUATION | NAV and price data | market data | Internal | High | L/H/H/M | Oracle Operator | EXT-PRICE-SOURCE, SVC-VALUATION, CT-ORACLE-ADAPTER | 4 |
| A-REDEMPTIONS | Redemption requests and settlement state | workflow state | Internal | High | M/H/H/H | Issuer (Example Issuer Bank) | CT-VAULT, SVC-APPROVAL | 6 |
| A-APPROVAL-RECORDS | Multi-party approval records | workflow evidence | Internal | High | M/H/M/M | Issuer (Example Issuer Bank) | SVC-APPROVAL, DS-POSTGRES | 5 |
| A-XCHAIN-MESSAGES | Cross-chain settlement messages | message | Internal | High | L/H/M/H | Issuer (Example Issuer Bank) | SVC-RELAYER, CT-SETTLEMENT | 4 |
| A-AUDIT-LOGS | Audit logs and security events | evidence | Confidential | High | M/H/M/M | Security Operations | SVC-AUDIT, SVC-MONITOR | 5 |
| A-SESSION | User sessions, API tokens and MFA state | credential | Restricted | High | H/H/M/L | Platform Engineering | SVC-API, UI-INVESTOR, UI-ISSUER | 2 |
| A-SECRETS-CONFIG | Secrets and environment configuration | credential | Restricted | High | H/H/M/L | Platform Engineering | SVC-API, DS-POSTGRES, INF-CICD | 2 |
| A-INVESTOR-KEYS | Investor wallet keys | cryptographic key | Restricted | High | H/H/M/H | Investors (synthetic professional investors) | EXT-WALLET | 1 |
| A-SOURCE-AND-PIPELINE | Source code, dependencies and CI pipeline | software | Internal | High | L/H/M/M | Platform Engineering | INF-CICD | 1 |

## Stakeholders

| Id | Stakeholder | Interest |
|---|---|---|
| SH-ISSUER | Issuer (Example Issuer Bank) | Issues and redeems tokens; legally responsible for the programme |
| SH-CUSTODIAN | Custodian (Example Custody Trust) | Holds the underlying simulated bonds; reports holdings |
| SH-INVESTOR | Investors (synthetic professional investors) | Hold, transfer and redeem tokens; privacy of KYC data |
| SH-COMPLIANCE | Compliance Officer | KYC/eligibility decisions and transfer restrictions |
| SH-ORACLE-OP | Oracle Operator | Publishes NAV / valuation data |
| SH-GOV-ADMIN | Governance Administrator | Contract configuration, upgrades and emergency actions through timelock |
| SH-AUDITOR | Auditor | Read-only verification of reserves, logs and controls |
| SH-REGULATOR | Regulator (simulated) | Investor protection, reporting, market integrity |
| SH-SECOPS | Security Operations | Detect and respond to security events |
| SH-ENGINEERING | Platform Engineering | Build, deploy and operate the platform |
