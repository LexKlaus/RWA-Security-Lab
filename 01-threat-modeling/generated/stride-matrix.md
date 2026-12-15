<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# STRIDE x Component Matrix

Number of threats whose primary target is each component. Empty rows are components that are only indirectly threatened (see W-01 warnings).

| Component | Layer | S | T | R | I | D | E |
|---|---|---|---|---|---|---|---|
| SVC-API | off-chain | 1 |  |  | 1 | 1 | 1 |
| SVC-ASSET-REGISTRY | off-chain |  | 1 |  |  |  |  |
| SVC-CUSTODIAN | off-chain | 1 |  |  |  |  |  |
| SVC-IDENTITY | off-chain |  |  |  |  |  |  |
| SVC-KYC | off-chain | 1 |  |  | 1 |  |  |
| SVC-VALUATION | off-chain |  | 1 |  |  |  |  |
| SVC-RECON | off-chain |  | 1 |  |  |  |  |
| SVC-APPROVAL | off-chain |  | 1 |  |  |  | 1 |
| SVC-SIGNER | off-chain | 1 |  |  | 1 |  | 1 |
| SVC-AUDIT | off-chain |  |  | 1 |  |  |  |
| SVC-MONITOR | off-chain |  |  | 1 |  |  |  |
| SVC-RELAYER | off-chain | 1 | 1 |  |  |  |  |
| DS-POSTGRES | off-chain |  | 1 |  |  |  |  |
| CT-TOKEN | on-chain |  |  |  |  |  | 1 |
| CT-IDENTITY-REGISTRY | on-chain | 1 | 1 |  | 1 |  | 1 |
| CT-COMPLIANCE | on-chain |  |  |  |  |  | 1 |
| CT-ASSET-REGISTRY | on-chain |  |  |  |  |  |  |
| CT-ORACLE-ADAPTER | on-chain |  | 2 |  |  | 1 |  |
| CT-RESERVE | on-chain |  | 1 | 1 |  |  |  |
| CT-VAULT | on-chain |  | 2 | 1 |  | 1 |  |
| CT-GOVERNANCE | on-chain |  | 1 | 1 |  | 1 | 1 |
| CT-SETTLEMENT | on-chain | 1 |  |  |  | 1 |  |
| UI-INVESTOR | application |  |  |  |  |  |  |
| UI-ISSUER | application |  |  |  |  |  |  |
| UI-CUSTODIAN | application |  |  |  |  |  |  |
| UI-COMPLIANCE | application |  |  |  |  |  |  |
| UI-SECMON | application |  |  |  |  |  |  |
| EXT-CUSTODY-FEED | external |  |  |  |  |  |  |
| EXT-KYC-PROVIDER | external |  |  |  |  |  |  |
| EXT-PRICE-SOURCE | external |  |  |  |  |  |  |
| EXT-WALLET | external |  |  |  |  | 1 |  |
| INF-NODE | infrastructure | 1 |  |  |  |  | 1 |
| INF-CICD | infrastructure |  | 1 |  | 1 |  |  |
| LEGAL-REGISTER | legal |  | 1 |  |  |  |  |
