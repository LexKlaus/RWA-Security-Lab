<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Trust Boundary Analysis

## TB-01 - Public clients to platform API

**Between:** Public / untrusted clients and Platform services (off-chain)

Investor browsers and scripts are untrusted; every request must be authenticated, authorised and validated server-side.

- **Crossing data flows:** DF-01 (Investor login and portfolio queries), DF-02 (KYC submission)
- **Threats at this boundary:** TM-034, TM-036, TM-035, TM-046, TM-037
- **Highest inherent risk:** TM-034 Broken object-level authorisation exposes another investor's holdings or KYC data (16, High)

## TB-02 - Staff consoles to platform API (privileged)

**Between:** Authenticated staff workstations and Platform services (off-chain)

Privileged operators can trigger issuance, KYC decisions and configuration changes; stronger authentication and approvals apply.

- **Crossing data flows:** DF-09 (Issuance request and approvals), DF-14 (Governance proposal and timelocked execution)
- **Threats at this boundary:** TM-036, TM-014, TM-035, TM-015, TM-021
- **Highest inherent risk:** TM-036 Session hijacking or credential stuffing (16, High)

## TB-03 - API to internal services and data stores

**Between:** Platform services (off-chain) and Platform services (off-chain)

Internal east-west traffic; services authenticate each other and the database enforces least privilege.

- **Crossing data flows:** DF-17 (Service audit events), DF-18 (API database access)
- **Threats at this boundary:** TM-034, TM-047, TM-039
- **Highest inherent risk:** TM-034 Broken object-level authorisation exposes another investor's holdings or KYC data (16, High)

## TB-04 - Off-chain platform to blockchain

**Between:** Platform services (off-chain) and Blockchain A (local Anvil, chain id 31337)

Transactions are submitted and events ingested through an RPC node; RPC responses can be wrong, delayed or reorganised.

- **Crossing data flows:** DF-04 (Identity and claim registration on-chain), DF-06 (Reserve attestation publication), DF-08 (NAV publication to oracle adapter), DF-11 (Mint or burn transaction), DF-16 (On-chain event ingestion)
- **Threats at this boundary:** TM-004, TM-022, TM-041, TM-002, TM-024, TM-011, TM-032, TM-025, TM-042
- **Highest inherent risk:** TM-004 Stale reserve attestation accepted as current (16, High)

## TB-05 - Key custody boundary

**Between:** Platform services (off-chain) and Key custody (signer / simulated HSM or MPC)

Only approved, content-verified requests may cross into the signer; keys never leave it.

- **Crossing data flows:** DF-04 (Identity and claim registration on-chain), DF-06 (Reserve attestation publication), DF-08 (NAV publication to oracle adapter), DF-10 (Approved mint or burn signing)
- **Threats at this boundary:** TM-001, TM-013, TM-014, TM-016, TM-017
- **Highest inherent risk:** TM-001 Unauthorised minting through a compromised minter key (15, High)

## TB-06 - External data providers to platform

**Between:** External data providers (simulated) and Platform services (off-chain)

Custodian statements, KYC outcomes and prices come from third parties and must be authenticated, validated and checked for freshness.

- **Crossing data flows:** DF-03 (KYC outcome webhook), DF-05 (Custodian holdings statement), DF-07 (Price data to valuation)
- **Threats at this boundary:** TM-012, TM-003, TM-023, TM-005
- **Highest inherent risk:** TM-012 Forged KYC provider webhook (16, High)

## TB-07 - Untrusted callers to smart contracts

**Between:** Public / untrusted clients and Blockchain A (local Anvil, chain id 31337)

Any account can call public contract functions with arbitrary inputs and ordering.

- **Crossing data flows:** DF-12 (Investor token transfer with compliance check), DF-13 (Redemption request and settlement)
- **Threats at this boundary:** TM-007, TM-026, TM-008, TM-010, TM-027, TM-028, TM-029, TM-045
- **Highest inherent risk:** TM-007 Transfer to an unverified or ineligible investor (16, High)

## TB-08 - Privileged on-chain roles to protocol state

**Between:** Key custody (signer / simulated HSM or MPC) and Blockchain A (local Anvil, chain id 31337)

Minter, pauser, oracle and governance roles can change supply and configuration; each role is a concentrated risk.

- **Crossing data flows:** DF-04 (Identity and claim registration on-chain), DF-08 (NAV publication to oracle adapter), DF-11 (Mint or burn transaction), DF-14 (Governance proposal and timelocked execution)
- **Threats at this boundary:** TM-018, TM-001, TM-019, TM-023, TM-009, TM-010, TM-020, TM-021
- **Highest inherent risk:** TM-018 Single administrator holds all roles (20, Critical)

## TB-09 - Chain A to chain B

**Between:** Blockchain A (local Anvil, chain id 31337) and Blockchain B (local Anvil, chain id 31338)

Messages between chains are carried by a relayer that the destination chain cannot verify natively.

- **Crossing data flows:** DF-15 (Cross-chain settlement message)
- **Threats at this boundary:** TM-030, TM-031, TM-033, TM-032
- **Highest inherent risk:** TM-030 Replayed or duplicated cross-chain settlement message (15, High)

## TB-10 - Legal ownership to on-chain record

**Between:** Legal / off-chain ownership domain and Blockchain A (local Anvil, chain id 31337)

The token balance is a representation; legal entitlement is determined off-chain. Divergence between the two is a key RWA risk.

- **Crossing data flows:** DF-20 (Legal register reconciliation)
- **Threats at this boundary:** TM-044, TM-006, TM-028, TM-045
- **Highest inherent risk:** TM-044 On-chain balance diverges from legal ownership register (15, High)

## TB-11 - Software supply chain to deployed artifacts

**Between:** Software supply chain and CI and Platform services (off-chain)

Compilers, libraries, container images and CI actions become part of the trusted computing base.

- **Crossing data flows:** DF-19 (Build and deployment)
- **Threats at this boundary:** TM-038, TM-019, TM-040, TM-043
- **Highest inherent risk:** TM-038 Secrets committed to the repository or leaked in logs (20, Critical)
