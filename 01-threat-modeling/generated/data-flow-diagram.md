<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Data Flow Diagram (generated)

Each subgraph is a trust zone; every edge is a data flow labelled with its id and the trust boundaries it crosses. Generated from `model/system.yaml`, so it cannot drift from the threat model.

```mermaid
flowchart LR
  subgraph Z_PUBLIC["Public / untrusted clients"]
    UI_INVESTOR["Investor Portal"]
    EXT_WALLET["Investor wallet (self-custodied)"]
  end
  subgraph Z_STAFF["Authenticated staff workstations"]
    UI_ISSUER["Issuer Dashboard"]
  end
  subgraph Z_PLATFORM["Platform services (off-chain)"]
    SVC_API["Platform API (FastAPI gateway)"]
    SVC_CUSTODIAN["Custodian Service"]
    SVC_IDENTITY["Investor Identity Service"]
    SVC_KYC["KYC Service"]
    SVC_VALUATION["Asset Valuation Service"]
    SVC_RECON["Reserve Reconciliation Service"]
    SVC_APPROVAL["Transaction Approval Service"]
    SVC_AUDIT["Audit Logging Service"]
    SVC_MONITOR["Security Monitoring Service"]
    SVC_RELAYER["Cross-chain Relayer (simulated)"]
    DS_POSTGRES[("Platform database (PostgreSQL)")]
  end
  subgraph Z_KEYS["Key custody (signer / simulated HSM or MPC)"]
    SVC_SIGNER["Transaction Signing Service (simulated HSM/MPC)"]
  end
  subgraph Z_EXTERNAL["External data providers (simulated)"]
    EXT_CUSTODY_FEED["Custodian holdings feed (simulated)"]
    EXT_KYC_PROVIDER["KYC provider (simulated)"]
    EXT_PRICE_SOURCE["Bond price source (simulated)"]
  end
  subgraph Z_CHAIN_A["Blockchain A (local Anvil, chain id 31337)"]
    CT_TOKEN["RWA Token Contract"]
    CT_IDENTITY_REGISTRY["Identity Registry Contract"]
    CT_ORACLE_ADAPTER["Oracle Adapter Contract"]
    CT_RESERVE["Reserve Verification Contract"]
    CT_VAULT["Tokenized Vault Contract"]
    CT_GOVERNANCE["Governance Contract (timelock + roles)"]
    INF_NODE["Blockchain node / RPC (Anvil)"]
  end
  subgraph Z_CHAIN_B["Blockchain B (local Anvil, chain id 31338)"]
    CT_SETTLEMENT["Cross-chain Settlement Simulator"]
  end
  subgraph Z_LEGAL["Legal / off-chain ownership domain"]
    LEGAL_REGISTER["Legal ownership register (off-chain)"]
  end
  subgraph Z_SUPPLY["Software supply chain and CI"]
    INF_CICD["CI/CD pipeline and dependencies"]
  end
  UI_INVESTOR -->|"DF-01 TB-01"| SVC_API
  UI_INVESTOR -->|"DF-02 TB-01"| SVC_KYC
  EXT_KYC_PROVIDER -->|"DF-03 TB-06"| SVC_KYC
  SVC_IDENTITY -->|"DF-04 TB-04/TB-05/TB-08"| CT_IDENTITY_REGISTRY
  EXT_CUSTODY_FEED -->|"DF-05 TB-06"| SVC_CUSTODIAN
  SVC_RECON -->|"DF-06 TB-04/TB-05"| CT_RESERVE
  EXT_PRICE_SOURCE -->|"DF-07 TB-06"| SVC_VALUATION
  SVC_VALUATION -->|"DF-08 TB-04/TB-05/TB-08"| CT_ORACLE_ADAPTER
  UI_ISSUER -->|"DF-09 TB-02"| SVC_APPROVAL
  SVC_APPROVAL -->|"DF-10 TB-05"| SVC_SIGNER
  SVC_SIGNER -->|"DF-11 TB-04/TB-08"| CT_TOKEN
  EXT_WALLET -->|"DF-12 TB-07"| CT_TOKEN
  EXT_WALLET -->|"DF-13 TB-07"| CT_VAULT
  UI_ISSUER -->|"DF-14 TB-02/TB-08"| CT_GOVERNANCE
  SVC_RELAYER -->|"DF-15 TB-09"| CT_SETTLEMENT
  INF_NODE -->|"DF-16 TB-04"| SVC_MONITOR
  SVC_API -->|"DF-17 TB-03"| SVC_AUDIT
  SVC_API -->|"DF-18 TB-03"| DS_POSTGRES
  INF_CICD -->|"DF-19 TB-11"| CT_TOKEN
  LEGAL_REGISTER -->|"DF-20 TB-10"| SVC_RECON
```
