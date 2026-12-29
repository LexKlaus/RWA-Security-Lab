# LinkedIn article draft - Module 09: Off-chain Web and API Security

Status: draft for review. Word count of the article body is checked by test REPO-11 (target 300-500).

<!-- article-start -->
**A tokenized bond can have flawless smart contracts and still leak every investor's identity through its portal.**

The central conclusion of this phase of my RWA Security Lab: isolation between investors must not depend on each developer remembering to check it. It belongs in one place, below the application code, and a test should prove that it works.

**The mechanism.** A fictional bank runs a portal for investors, their firms, issuer staff, compliance, the custodian and an auditor. Every request carries a session that lives on the server. Every endpoint declares who may call it. Every database transaction carries the caller's identity, and PostgreSQL row-level security returns only the rows that caller may see. If a query forgets its filter, it still returns nothing foreign.

**The risks.** Broken object-level authorisation leads the OWASP API Security Top 10: change a number in the address and read someone else's file. Close behind are administrative functions protected only by a hidden button, stolen sessions, forged "KYC passed" messages, and personal data in logs and error messages.

**The lab demonstration.** A test calls 25 endpoints as each of six roles, 150 calls, and compares every answer with one access matrix. Other tests replay one-time codes, forge webhooks and race two redemptions against the same balance. Then I switched off 24 controls, one at a time, to see whether the tests notice. They missed one: nobody had tested that a disabled account cannot sign in again. The control worked, but a future mistake would have gone unseen. That test now exists.

**Controls.** Server-side sessions with short limits, a one-time code before sensitive actions, encrypted personal data that is masked by default, an audited reason for each full view, signed webhooks with a replay check, a second person for asset changes, and a tamper-evident audit log.

**Implications for financial institutions.** Ask your platform provider where tenant isolation is enforced, and what happens when a developer forgets it. Treat a KYC provider's message as evidence, not as a decision. Separate the account that changes the database from the account that serves customers.

**Key takeaway:** put isolation below the code that can forget it, then remove each control once to prove that your tests would notice.

All people, firms and data are fictional; this is a laboratory simulation, and mapping to a standard is not certification.

References: OWASP API Security Top 10 (2023), OWASP ASVS 5.0, RFC 6238, PostgreSQL row security documentation.

#APISecurity #OWASP #Tokenization #RWA #AppSec #Cybersecurity #FinancialServices #Privacy
<!-- article-end -->
