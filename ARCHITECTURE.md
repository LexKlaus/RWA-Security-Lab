# Architecture - RWA Security Lab

> **Simulation notice.** This document describes a *simulated*, educational platform. "Example Issuer Bank",
> "Example Custody Trust", every investor, bond and price are fictional. Token balances in the lab are
> **representations of simulated claims, not legally enforceable ownership** (see [§7](#7-legal-technical-boundary-tb-10)).

| | |
|---|---|
| Status | Modules 01-09 are implemented (Phase 5); monitoring follows in Phase 6. The status per module is in [README.md](README.md#2-status) |
| Version | 0.5.0, 2026-12-29 |
| Machine-readable model | [`01-threat-modeling/model/system.yaml`](01-threat-modeling/model/system.yaml) - components, zones, trust boundaries and data flows below use the same IDs |
| Decisions | [Architecture Decision Records](docs/architecture/adr/) |

## 1. Business scenario

Example Issuer Bank (the *issuer*) runs a programme of tokenized government bonds. The underlying, simulated
bonds (e.g. `SIM-EXAMPLIA-2031`, a fictional 3.25% sovereign note) are held by Example Custody Trust (the
*custodian*). The issuer mints permissioned ERC-20 tokens that represent claims on those holdings and sells them
to KYC-verified professional investors. Investors may transfer tokens only to other eligible investors and
may redeem them through an asynchronous, approval-gated vault. Valuation (NAV) comes from an oracle; reserves are
reconciled and attested with Merkle proofs; a second local chain simulates cross-chain settlement.

## 2. Context

```mermaid
flowchart TB
  investor([Investor - synthetic]):::ext
  staff([Issuer / Compliance / Custodian staff]):::staff
  auditor([Auditor - read only]):::staff
  subgraph LAB["RWA Security Lab (local only)"]
    apps["Application layer<br/>portals and dashboards"]
    offchain["Off-chain services<br/>FastAPI + PostgreSQL"]
    signer["Signing service<br/>(simulated HSM/MPC)"]
    chainA[("Chain A - Anvil 31337<br/>RWA contracts")]
    chainB[("Chain B - Anvil 31338<br/>settlement simulator")]
    mon["Security monitoring"]
  end
  kyc["KYC provider (simulated)"]:::ext
  custody["Custodian records feed (simulated)"]:::ext
  price["Bond price source (simulated)"]:::ext
  legal["Legal ownership register (off-chain)"]:::legal

  investor -->|TB-01| apps
  staff -->|TB-02| apps
  auditor -->|TB-02| mon
  apps --> offchain
  offchain -->|TB-05| signer
  signer -->|TB-04 / TB-08| chainA
  investor -->|TB-07 wallet tx| chainA
  chainA <-->|TB-09 relayer| chainB
  kyc -->|TB-06| offchain
  custody -->|TB-06| offchain
  price -->|TB-06| offchain
  legal -.->|TB-10 reconciliation| offchain
  chainA -->|events| mon
  offchain -->|audit events| mon

  classDef ext fill:#fff4e5,stroke:#b36b00
  classDef staff fill:#e8f1ff,stroke:#1f5fbf
  classDef legal fill:#f3e8ff,stroke:#6b21a8
```

## 3. Components by layer

```mermaid
flowchart LR
  subgraph APP["Application layer (React + TypeScript + ethers.js)"]
    UI1[Investor Portal]
    UI2[Issuer Dashboard]
    UI3[Custodian Dashboard]
    UI4[Compliance Dashboard]
    UI5[Security Monitoring Dashboard]
  end
  subgraph OFF["Off-chain layer (Python / FastAPI / PostgreSQL)"]
    API[Platform API]
    AR[Asset Registry Service]
    CU[Custodian Service]
    ID[Investor Identity Service]
    KY[KYC Service]
    VA[Asset Valuation Service]
    RR[Reserve Reconciliation Service]
    AP[Transaction Approval Service]
    SG[Signing Service - simulated HSM/MPC]
    AU[Audit Logging Service]
    MO[Security Monitoring Service]
    RL[Cross-chain Relayer - simulated]
    DB[(PostgreSQL)]
  end
  subgraph ON["On-chain layer (Solidity 0.8.39, OpenZeppelin 5.7.0)"]
    TK[RWA Token - ERC-20 + ERC-3643 principles]
    IR[Identity Registry]
    CP[Compliance]
    AS[Asset Registry]
    OR[Oracle Adapter]
    RV[Reserve Verification]
    VT[Tokenized Vault - ERC-4626 / ERC-7540 concepts]
    GV[Governance - roles, timelock, pause]
    XS[Cross-chain Settlement Simulator]
  end
  UI1 & UI2 & UI3 & UI4 & UI5 --> API
  API --> AR & CU & ID & KY & VA & RR & AP & AU
  API --> DB
  AP --> SG
  SG --> TK & IR & OR & RV & VT & GV
  TK --> CP --> IR
  VT --> TK
  VT --> OR
  TK --> RV
  RV --> AS
  RL --> XS
  TK -. events .-> MO
  VT -. events .-> MO
  GV -. events .-> MO
  AU --> MO
```

| Layer | Component | Responsibility | Module |
|---|---|---|---|
| Off-chain | Asset Registry Service | Master record of simulated bond positions eligible as reserves | 02 |
| Off-chain | Custodian Service | Ingests and signs custodian holdings statements | 02 |
| Off-chain | Investor Identity Service | Investor master data, wallet binding, identity lifecycle | 03 |
| Off-chain | KYC Service | Simulated KYC checks; issues eligibility claims | 03, 09 |
| Off-chain | Asset Valuation Service | Computes NAV; publishes to the oracle adapter | 06 |
| Off-chain | Reserve Reconciliation Service | Compares supply with reserves; builds Merkle attestations | 02 |
| Off-chain | Transaction Approval Service | M-of-N approval workflow | 04 |
| Off-chain | Signing Service | Holds operational keys; signs only approved, policy-compliant requests | 04 |
| Off-chain | Audit Logging Service | Append-only, hash-chained audit log | 10 |
| On-chain | RWA Token | Permissioned ERC-20; transfer hooks call Compliance | 03 |
| On-chain | Identity Registry | Wallet -> identity -> claim references (no PII) | 03 |
| On-chain | Compliance | Eligibility, jurisdiction, holding-limit rules | 03 |
| On-chain | Asset Registry | Bond identifiers and document hashes | 02 |
| On-chain | Oracle Adapter | NAV with freshness, bounds, deviation checks | 06 |
| On-chain | Reserve Verification | Merkle roots; supply <= attested reserves | 02 |
| On-chain | Tokenized Vault | Subscriptions and asynchronous redemptions | 07 |
| On-chain | Governance | AccessControl roles, TimelockController, pause | 05 |
| On-chain | Cross-chain Settlement Simulator | Lock/mint, burn/mint, DvP on two local chains | 08 |

**Shared-code rule.** Contracts live once under `contracts/src/` and services once under `backend/`. Module
directories (`01-...` to `10-...`) contain documentation, scenarios, module-specific tests and evidence, and
import the shared code rather than copying it (ADR-0002).

## 4. Trust zones and trust boundaries

```mermaid
flowchart TB
  subgraph Z_PUBLIC["Z-PUBLIC untrusted"]
    INV[Investor browser / wallet]
  end
  subgraph Z_STAFF["Z-STAFF partially trusted"]
    STF[Staff consoles]
  end
  subgraph Z_EXTERNAL["Z-EXTERNAL partially trusted"]
    EXT[KYC / custodian / price feeds]
  end
  subgraph Z_PLATFORM["Z-PLATFORM trusted"]
    API2[API] --- SVC[Services] --- DB2[(DB)]
  end
  subgraph Z_KEYS["Z-KEYS highly trusted"]
    SGN[Signer]
  end
  subgraph Z_CHAIN_A["Z-CHAIN-A public-verifiable"]
    CTR[Contracts]
  end
  subgraph Z_CHAIN_B["Z-CHAIN-B public-verifiable"]
    XS2[Settlement]
  end
  subgraph Z_LEGAL["Z-LEGAL authoritative"]
    REG[Legal register]
  end
  subgraph Z_SUPPLY["Z-SUPPLY partially trusted"]
    CI[CI, packages, compilers]
  end
  INV ==>|TB-01| API2
  STF ==>|TB-02| API2
  API2 ==>|TB-03| SVC
  SVC ==>|TB-04| CTR
  SVC ==>|TB-05| SGN
  EXT ==>|TB-06| SVC
  INV ==>|TB-07| CTR
  SGN ==>|TB-08 privileged roles| CTR
  CTR ==>|TB-09| XS2
  REG ==>|TB-10| CTR
  CI ==>|TB-11| SVC
```

| ID | Boundary | Why it matters | Principal controls |
|---|---|---|---|
| TB-01 | Public clients -> platform API | Untrusted input, account takeover, BOLA | CTL-21, CTL-22, CTL-23, CTL-24 |
| TB-02 | Staff consoles -> platform API | Privileged functions, insider risk | CTL-21 (MFA step-up), CTL-22, CTL-03 |
| TB-03 | API -> internal services / DB | Lateral movement, SQL injection, log tampering | CTL-22, CTL-23, CTL-40 |
| TB-04 | Off-chain -> blockchain | Wrong/late RPC data, failed or reordered tx | CTL-38, CTL-13, CTL-29 |
| TB-05 | Key custody | Key theft, blind signing, signer-as-oracle | CTL-36, CTL-05, CTL-03 |
| TB-06 | External providers -> platform | Forged webhooks, stale or bad data | CTL-25, CTL-12, CTL-14 |
| TB-07 | Untrusted callers -> contracts | Arbitrary calls, ordering, reentrancy | CTL-09, CTL-16, CTL-18 |
| TB-08 | Privileged roles -> protocol state | Unbacked minting, malicious upgrades, abuse of pause | CTL-01, CTL-02, CTL-06, CTL-07, CTL-41 |
| TB-09 | Chain A <-> chain B | Replay, forgery, finality, partial settlement | CTL-19, CTL-20, CTL-39 |
| TB-10 | Legal register <-> token record | Divergent "truths" about ownership | CTL-34, CTL-37, CTL-42 |
| TB-11 | Supply chain -> artifacts | Malicious dependency, compiler, action or image | CTL-32, CTL-31, CTL-27 |

The full per-boundary analysis (crossing flows, threats, highest risk) is generated in
[`01-threat-modeling/generated/trust-boundary-analysis.md`](01-threat-modeling/generated/trust-boundary-analysis.md)
and the complete data-flow diagram in
[`01-threat-modeling/generated/data-flow-diagram.md`](01-threat-modeling/generated/data-flow-diagram.md).

## 5. Key data flows

### 5.1 Issuance (DF-09 -> DF-10 -> DF-11), reserve-gated and multi-party approved

```mermaid
sequenceDiagram
  autonumber
  actor Req as Issuer operator (requester)
  actor A1 as Approver 1
  actor A2 as Approver 2
  participant API as Platform API
  participant APR as Approval Service
  participant SGN as Signer (simulated HSM)
  participant RV as Reserve Verification
  participant TK as RWA Token
  participant AUD as Audit Log
  Req->>API: Request mint(investor, amount) [TB-02, MFA]
  API->>APR: Create request, digest = EIP-712 hash of payload
  APR->>AUD: request.created
  A1->>APR: Approve digest (EIP-712 signature)
  A2->>APR: Approve digest (EIP-712 signature)
  Note over APR: quorum 2-of-3, distinct approvers, requester excluded
  APR->>SGN: Sign tx [TB-05]
  SGN->>SGN: Policy: decode calldata == approved payload? target allow-listed? limits?
  SGN->>TK: mint(investor, amount) [TB-04, TB-08]
  TK->>RV: supply + amount <= attested eligible reserves? fresh?
  TK->>TK: Compliance: investor eligible?
  TK-->>AUD: Minted event -> monitoring
```

### 5.2 Investor transfer (DF-12)

```mermaid
sequenceDiagram
  actor S as Sender wallet
  participant TK as RWA Token
  participant CP as Compliance
  participant IR as Identity Registry
  S->>TK: transfer(to, amount) [TB-07]
  TK->>TK: paused? frozen?
  TK->>CP: canTransfer(from, to, amount)
  CP->>IR: isVerified(to)? claim valid, not expired, not revoked, trusted issuer?
  IR-->>CP: true / false
  CP-->>TK: allow / deny
  TK-->>S: Transfer event or revert (alert on repeated denials)
```

### 5.3 Asynchronous redemption (DF-13), ERC-7540 concepts

```mermaid
stateDiagram-v2
  [*] --> Pending: requestRedeem(shares) - shares escrowed, requestId emitted
  Pending --> Claimable: approve (M-of-N, NAV fresh, liquidity available)
  Pending --> Cancelled: cancel / reject
  Claimable --> Claimed: claim() - assets paid once
  Claimed --> [*]
  Cancelled --> [*]
  note right of Claimable: Oracle stale -> stays Pending (safe state)
```

## 6. Privileged roles

```mermaid
flowchart TB
  TL["TimelockController<br/>(min delay, proposer = governance multisig)"]
  GA[Governance Administrator<br/>multisig]
  GA -->|propose / execute| TL
  TL -->|DEFAULT_ADMIN_ROLE| ROLES
  subgraph ROLES[Role grants - Module 05]
    MIN[MINTER - signer key A]
    BUR[BURNER - signer key B]
    PAU[PAUSER - security ops; cannot unpause]
    ORA[ORACLE_OPERATOR]
    CMP[COMPLIANCE_OFFICER / claim issuer]
    CUS[CUSTODIAN - reserve attestations]
    ISS[ISSUER - programme configuration]
    AUDR[AUDITOR - read only, no on-chain write]
  end
```

| Role | May | Must not | Key dependency |
|---|---|---|---|
| Governance Administrator | Propose/execute timelocked changes, grant/revoke roles via timelock | Mint, attest reserves, act without delay | Multisig signers |
| Issuer | Request issuance/redemption, configure programme parameters (timelocked) | Approve own requests, mint directly | Approval quorum |
| Minter / Burner | Mint/burn only after approval and reserve check | Grant roles, change compliance | Signer policy |
| Custodian | Publish signed reserve attestations | Mint, change valuation | Custodian key |
| Compliance Officer | Issue/revoke claims, freeze addresses, approve recovery | Mint, upgrade | Claim-issuer key |
| Oracle Operator | Publish NAV within bounds | Bypass circuit breaker, change bounds | Oracle key |
| Pauser | Pause immediately | Unpause (governance only) | Security operations |
| Auditor | Read everything | Any write | - |

Separation-of-duties constraints and their tests are part of Module 05 (CTL-01, CTL-02).

## 7. Legal-technical boundary (TB-10)

A token balance is a technical record. Who legally owns the bond claim is decided by programme documentation and
the off-chain register (in the real world: securities law, custody agreements, insolvency law). The lab therefore:

- designates, per programme, which register is the *register of record* (CTL-42),
- reconciles the on-chain ledger with the off-chain register and reports breaks (CTL-34),
- supports governed recovery/forced transfer so the two can be re-aligned (CTL-37),
- labels every UI and document as a simulation with no legal effect.

## 8. Deployment view (local development)

```mermaid
flowchart LR
  subgraph HOST["Developer machine (loopback only)"]
    subgraph COMPOSE["docker compose - network 'lab'"]
      ANV["anvil :8545<br/>chain 31337"]
      ANVB["anvil-b :8545<br/>chain 31338 (profile crosschain)"]
      PG[("postgres 18.7 :5432")]
      BE["backend (FastAPI) :8000<br/>database role rwa_app"]
      PO["portal (nginx) :8080<br/>static files, /api proxy"]
      MI["secrets-init, migrate<br/>one-shot at start"]
    end
    FORGE["forge / cast on host"]
    PYT["pytest / tmtool on host"]
  end
  PO --> BE
  BE --> ANV
  BE --> PG
  MI --> PG
  FORGE -->|127.0.0.1:8545| ANV
```

Security posture of the local environment (CTL-33 and ADR-0004): ports bound to `127.0.0.1`, no default secrets
(Compose refuses to start without `POSTGRES_PASSWORD`), containers run as non-root with `no-new-privileges` and
dropped capabilities, the API receives its secrets as files and only a restricted database role (ADR-0017), contracts refuse to deploy on non-lab chain ids, the backend refuses non-local RPC/DB URLs.

## 9. Technology and dependencies

| Area | Choice (pinned) | Notes |
|---|---|---|
| Contracts | Solidity 0.8.39, EVM `osaka` | 0.8.39 fixes a storage-corruption bug in recursive struct copies (ADR-0003) |
| Framework | Foundry 1.10.1 (forge, anvil, cast) | Release tarball SHA-256 pinned in `infrastructure/anvil/Dockerfile` |
| Libraries | OpenZeppelin Contracts v5.7.0, forge-std v1.18.0 | Git submodules pinned to tag commits |
| Backend | Python 3.13, FastAPI 0.168.1, Pydantic Settings 2.16.4, psycopg 3.3.10 | `backend/uv.lock` with hashes |
| Data | PostgreSQL 18.7 (alpine, digest-pinned) | No Redis: sessions are in PostgreSQL, rate limits in the API process (ADR-0018) |
| Frontend | React 19.3.1, TypeScript 7.1.2, ethers 6.18.0, Tailwind CSS 4.3.5, Vite 8.4.6 | `frontend/package-lock.json` with integrity hashes; Node and nginx images digest-pinned |
| Security tools | Slither 0.11.6, Semgrep 1.189.0, Gitleaks 8.30.1, Echidna 2.4.0 (Phase 4), SMTChecker (built into solc) | See ROADMAP for when each is introduced |

```mermaid
flowchart LR
  OZ[OpenZeppelin 5.7.0] --> CT[contracts/src]
  FS[forge-std 1.18.0] --> TS[contracts/test]
  SOLC[solc 0.8.39] --> CT
  CT --> ABI[ABIs] --> BE2[backend] & FE[frontend]
  BE2 --> PG2[(PostgreSQL 18.7)]
  BE2 --> RPC[Anvil RPC]
  CI2[GitHub Actions - SHA pinned] --> CT & BE2
```

## 10. Standards positioning

| Standard | Lab implementation | Status |
|---|---|---|
| ERC-20 | OpenZeppelin ERC20 | Implemented (Module 03) |
| ERC-3643 (T-REX) | **Educational approximation** of identity registry, compliance and permissioned transfers; not the full interface set | Implemented (Module 03, ADR-0007) |
| ERC-4626 | OpenZeppelin ERC4626 with inflation-attack mitigations | Implemented (Module 07) |
| ERC-7540 | **Concept demonstration** of asynchronous redeem requests | Implemented (Module 07, ADR-0015) |
| EIP-712 | OpenZeppelin EIP712 + ECDSA | Implemented (Modules 02, 04, 08) |

Whether each implementation is standards-compliant or an approximation is stated in the module README.
