# LinkedIn article draft - Module 04: Wallet and Transaction Signing Security

Status: draft for review. Word count of the article body is checked by test REPO-11 (target 300-500).

<!-- article-start -->
**In tokenized finance, whoever controls the signature controls the money supply.**

In my RWA Security Lab, a fictional bank issues a tokenized government bond. In the previous phase one minter key could create tokens, limited only by attested reserves. This phase replaces that key with a maker-checker process enforced by code.

**The mechanism.** An issuance request is submitted by the Issuer and needs signatures from two of three approvers. Each approval is an EIP-712 typed signature over the target contract, the hash of the exact calldata, the requester, a single-use nonce and a deadline. The signature domain binds the chain and the contract. The approval contract checks that signers are distinct registered approvers, sorted by address so duplicates cannot be counted twice, and that the requester is never an approver.

**The risks.** Replay of an approval on another chain, contract or day. One approver counted twice. Malleable or malformed signatures. Keys extracted from the signing service. And the realistic one: an approver tricked into signing something other than what the screen showed.

**The lab demonstration.** I first built the naive verifier many early contracts used: ecrecover over the amount and recipient. One approval was accepted five times, on two other deployments, on another chain, in a malleable form, years later, and with an all-zero signature when no signer was configured. The same attacks against the EIP-712 quorum all failed with specific errors. Each approver signs through a simulated HSM that decodes the calldata itself, including a call nested inside a timelock schedule, and refuses if one field differs from the intent shown. On a local chain, a tampered request was refused by all three signers, a two-of-three mint executed, and its replay was rejected. Removing each check in turn made the tests fail every time.

**Controls.** On-chain M-of-N approval, EIP-712 with nonce, expiry and domain separation, content verification at the signer, allow-lists and limits at the key, and no generic sign-this-hash function.

**Implications for financial institutions.** Treat on-chain issuance like payment release: dual control enforced by the system rather than by procedure. Breaking the cryptography is not the realistic threat; blind signing is. Approval tooling must decode and display what will actually execute. Keys belong in HSM or MPC custody with policy evaluated at the key. Short-lived, single-use approvals avoid creating bearer instruments.

**Key takeaway:** an approval should authorise one exact action, once, in one place, for a short time, and the person approving must see what they are approving.

All entities, keys and data are fictional; the HSM is a simulation and this is a laboratory exercise, not production guidance.

References: EIP-712, EIP-2, OpenZeppelin Contracts 5.7, OWASP SCSVS, ISO/IEC 27001:2022, NIST CSF 2.0.

#Tokenization #RWA #DigitalAssets #Cybersecurity #SmartContracts #KeyManagement #Multisig #FinancialServices
<!-- article-end -->
