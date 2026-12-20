# LinkedIn article draft - Module 03: On-chain Identity and Compliance

Status: draft for review. Word count of the article body is checked by test REPO-11 (target 300-500).

<!-- article-start -->
**A permissioned token is only as permissioned as its weakest transfer path.**

In my RWA Security Lab I built an identity and compliance layer for a fictional tokenized bond, inspired by ERC-3643 but deliberately simplified. The goal: only verified, eligible investors can receive or pass on the token, and no personal data ever reaches the chain.

**The mechanism.** Each investor is represented on-chain by a salted 32-byte reference, never a name. Trusted claim issuers, here a simulated KYC provider, write claims with an expiry date for two topics: KYC passed, and eligible professional investor. Every mint, transfer and transferFrom runs through one hook in the token that asks a compliance contract four questions: is the receiver verified, is the sender verified, is either in a blocked jurisdiction, would the receiver exceed the holding limit. Validity is evaluated at the moment of use. When a claim expires, is revoked, or its issuer is removed from the trusted list, the next transfer fails without anyone cleaning up.

**The risks.** Tokens reaching unverified wallets through a forgotten path. Expired or revoked KYC still granting access. A compromised KYC provider. Unauthorised changes to identity links. Personal data written to an immutable ledger. Lost wallets stranding an investor's entitlement.

**The lab demonstration.** Unit and fuzz tests attack every path with unregistered, claimless, retail and expired investors. An invariant run of 8,192 random calls, mixing transfers with revocations, issuer removal and time jumps, recorded zero cases of an unverified wallet receiving tokens. A mutation check removed each control in turn and the tests failed every time. A privacy test hashed 10,000 guessed investor ids: unsalted references were reversed instantly, salted ones not at all. A static analysis rule fails the build if a contract ever gains a text field.

**Controls.** Identity registry with trusted issuers per topic, claim expiry and revocation. Compliance on the single balance-change hook. Salted references only. Freeze, pause, and a wallet recovery that needs one role to propose, another to execute, a two-day delay and the same identity.

**Implications for financial institutions.** On-chain rules turn compliance into a preventive control, which moves the work to keeping claims current. De-listing a KYC provider instantly blocks every investor it vouched for. That is correct for a breach and painful for a late renewal, so expiry monitoring and a re-verification playbook matter as much as the code. Wallet recovery is a forced transfer and deserves corporate-action governance.

**Key takeaway:** enforce eligibility in one place every transfer must pass, keep identity off-chain, and plan the operations that strict enforcement creates.

All entities and data are fictional; this is a laboratory simulation and not a conformant ERC-3643 implementation.

References: ERC-3643, OpenZeppelin Contracts 5.7, GDPR Art. 25, ISO/IEC 27001:2022, NIST CSF 2.0.

#Tokenization #RWA #DigitalIdentity #KYC #Compliance #BlockchainSecurity #SmartContracts #FinancialServices
<!-- article-end -->
