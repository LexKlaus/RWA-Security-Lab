# Module 09 - Off-chain Web and API Security

> **Status: implemented in Phase 5 (2026-12-29).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-5-evidence/`](../docs/reports/phase-5-evidence/). All people, firms, accounts, documents and
> balances are fictional, and multi-factor authentication is simulated. Mapping to OWASP documents is for learning; it
> is not a claim of compliance or certification.

## 1. Executive Summary

The smart contracts of the earlier modules decide who may hold a token. This module protects everything around them:
the investor portal, the administrative API and the personal data behind both. Its main result is **AC-08: records of
investors and organisations stay isolated**, shown at three levels:

- **Database.** PostgreSQL row-level security decides which rows a caller sees. A query that forgets its filter
  still returns only permitted rows.
- **API.** Every endpoint declares its roles. A test compares all routes with one access matrix and calls 25 endpoints
  as each of six roles (150 calls).
- **Running system.** Fictional users of two firms act through the portal's web server and try to reach each other's
  records.

Around that core: server-side sessions with a simulated one-time code for sensitive actions, signed webhooks that
cannot be replayed, encrypted and masked personal data, rate limits, a two-person rule for asset records and a
hash-chained audit log.

Results: 153 API tests, 15 portal tests and 15 end-to-end checks passed, a passive ZAP scan reported no medium or
high alert, and the tests caught the removal of each of 24 controls. The manual Burp Suite review planned for this phase
was **not** done; section 9 has the checklist.

## 2. Business Context

Example Issuer Bank (fictional) offers its tokenized bond to two client firms, Alpha Example Capital and Beta Sample
Asset Management. Both use the same portal. A leak between them would be a privacy breach, a loss of commercial
confidence and, in reality, a reportable incident. Staff use the same API for decisions that move value.

| Stakeholder | What they need from this module |
|---|---|
| Investor (simulated) | Sees and changes only the own records; identity data is protected |
| Client firm administrator | Sees the firm's investors, but not their KYC cases and never another firm |
| Issuer operator | Decides redemptions and asset changes, never alone for asset records; sees no names |
| Compliance officer | Decides KYC; sees names masked and unmasks them only with a reason |
| Custodian, auditor | Read access to their area; the auditor can check the audit log |

## 3. Technical Background

- **Object-level authorisation** answers "may this caller see *this record*?". **Function-level authorisation**
  answers "may this caller use *this operation*?". They fail independently, so they are tested independently.
- **Row-level security (RLS)** makes PostgreSQL add a condition to every query of a role. The API sets the caller's
  identity for each transaction; policies compare it with each row.
- **Server-side sessions** can be ended at once. The cookie is a random reference without content.
- **Cross-site request forgery (CSRF)**: another website makes the browser send a request with the user's cookie. A
  strict cookie, a session-bound token and an origin check each stop it.
- **TOTP (RFC 6238)** derives a 6-digit code from a shared secret and the time.
- **Authenticated encryption with associated data** binds a value to its place. A ciphertext moved to another
  person's row fails to decrypt.

## 4. System Architecture

```mermaid
flowchart LR
    U["Browser: investor or staff"] -->|"127.0.0.1:8080, same origin"| N
    K["KYC provider (simulated)"] -->|"HMAC-signed webhook"| N
    subgraph STACK["Docker Compose network"]
        N["portal: nginx, static files and /api proxy"] --> G
        subgraph API["backend: FastAPI"]
            G["Body limit, headers, generic errors"] --> S["Session, CSRF, rate limit"]
            S --> F["Declared roles and one-time code"]
            F --> H["Handler and field encryption"]
        end
        H -->|"role rwa_app, caller context per transaction"| P[("PostgreSQL: row-level security, audit chain")]
        M["migrate (one-shot): the only user of the owner account"] --> P
        X["secrets-init (one-shot)"] -.->|"files in a volume"| API
    end
```

| Component | Code | Role |
|---|---|---|
| Access policy, sessions, tenant context | [`backend/app/api/core.py`](../backend/app/api/core.py) | `Access(roles, mfa)` per route; `tx(principal)` sets the RLS context |
| Endpoints | [`routes_auth.py`](../backend/app/api/routes_auth.py), [`routes_investor.py`](../backend/app/api/routes_investor.py), [`routes_admin.py`](../backend/app/api/routes_admin.py), [`routes_webhook.py`](../backend/app/api/routes_webhook.py) | 29 endpoints under `/api/v1` |
| Middleware and errors | [`backend/app/api/setup.py`](../backend/app/api/setup.py) | 16 KiB body limit, headers, errors that repeat no input |
| Authentication primitives | [`backend/app/services/auth.py`](../backend/app/services/auth.py) | Argon2id, TOTP, tokens, webhook signature, rate limiter |
| Field encryption | [`backend/app/crypto/fieldenc.py`](../backend/app/crypto/fieldenc.py) | AES-256-GCM bound to table, column and record |
| Schema, policies, grants | [`0002`](../backend/app/db/migrations/0002_phase5_platform.sql), [`0003`](../backend/app/db/migrations/0003_phase5_encrypt_pii_and_rls.sql) | RLS policies, audit chain, encryption of rows from earlier phases |
| Access matrix | [`access-matrix.yaml`](access-matrix.yaml) | Single source of truth for function access |
| Portal | [`frontend/`](../frontend/README.md) | React views per role |
| Design decisions | [ADR-0017](../docs/architecture/adr/ADR-0017-api-security-architecture.md), [ADR-0018](../docs/architecture/adr/ADR-0018-rate-limiting-without-redis.md) | Sessions, RLS, secrets; rate limiting without Redis |

| Investor view | Compliance view, after an audited reveal |
|---|---|
| ![Investor portal with fictional data](evidence/portal-investor.png) | ![Compliance dashboard with fictional data](evidence/portal-compliance.png) |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-012 | Forged KYC provider webhook | 16 High | API-HOOK-01..11, E2E-P5-07, 08 |
| TM-034 | Another investor's holdings or KYC data exposed | 16 High | API-AUTHZ-04..08, API-RLS-01..06, API-PII-06, E2E-P5-04, 05 |
| TM-035 | Investor reaches administrative functions | 15 High | API-AUTHZ-01..03, 09..11, E2E-P5-06 |
| TM-036 | Session hijacking or credential stuffing | 16 High | API-AUTH-01..19, API-RL-03, 05, E2E-P5-03, 12 |
| TM-037 | API resource exhaustion | 8 Medium | API-RL-01..06, API-IN-05 |
| TM-039 | Audit log tampering or deletion (Module 10) | see register | API-AUD-01..08 |
| TM-046 | KYC data exposed or over-collected | 12 High | API-PII-01..15, E2E-P5-15 |
| TM-047 | SQL injection or over-privileged database access | 15 High | API-RLS-04, 05, API-AUTH-15, API-IN-04, E2E-P5-14, Semgrep rule |

## 6. Security Assumptions

1. The lab runs on one machine and all ports are bound to `127.0.0.1`. Traffic is therefore plain HTTP; browsers treat
   this address as trustworthy enough for `Secure` cookies. Any other deployment needs TLS and HSTS.
2. The host, Docker and the database owner account are trusted.
3. There is one API process ([ADR-0018](../docs/architecture/adr/ADR-0018-rate-limiting-without-redis.md)).
4. The account directory is fixed: ten fictional accounts with generated passwords. Registration, password change and
   recovery are not part of the lab.
5. The off-chain approval of a redemption is a business decision only. Settlement still needs the on-chain quorum and
   queue of Modules 04 and 07; the portal is not connected to them.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-21 Authentication, simulated MFA, sessions | **implemented** | Argon2id; session token stored as a hash; idle limit 15 min, absolute 8 h; one-time code within 10 min for changes; single use; CSRF token and origin check | API-AUTH-01..19; API-MUT-02..08, 10, 11; E2E-P5-03, 12 |
| CTL-22 Object, function and tenant authorisation | **implemented** | Access matrix; RLS on nine tables; restricted database role; two-person rule; wallet binding by signature | API-AUTHZ-01..12; API-RLS-01..06; API-WAL-01..04; API-MUT-01, 15..18, 22, 23; E2E-P5-02, 04..06, 14 |
| CTL-23 Input validation | **implemented** | Strict schemas, unknown fields refused, amounts as decimal strings, body limit, parameterised SQL | API-IN-01..06; API-MUT-24; E2E-P5-10 |
| CTL-24 Rate limits and quotas | **implemented** | Limits per address, account and operation; account lock; page size limit | API-RL-01..06; API-AUTH-12, 13; API-MUT-09, 12 |
| CTL-25 Webhook verification | **implemented** | HMAC-SHA-256 over time and body, 5-minute window, each event id once, two secrets during rotation | API-HOOK-01..11; API-MUT-13, 14, 19; E2E-P5-07, 08 |
| CTL-26 KYC data protection | **implemented** | Field encryption; masking; audited reveal with a reason; nothing personal in logs or errors | API-PII-01..15; API-MUT-20, 21, 24; E2E-P5-15 |
| CTL-27 Secret management | partial | Secrets generated per installation, passed as files; the API never gets the owner password. No managed store, no scheduled rotation | REPO-15; API-IN-08; E2E-P5-13 |
| CTL-28 Tamper-evident audit log | partial | Hash chain over every operation and refusal of the API. Removing the newest entries is not detected | API-AUD-01..08; E2E-P5-11 |
| CTL-40 Append-only audit storage | partial | API role can insert and read, not change or delete. No external anchor yet | API-RLS-04; API-AUD-08; E2E-P5-14 |

### OWASP API Security Top 10 (2023)

| Risk | Control in the lab | Evidence | Gap |
|---|---|---|---|
| API1 Broken object level authorization | RLS; foreign and missing records give the same answer | API-AUTHZ-04..08, API-RLS | - |
| API2 Broken authentication | Sessions, step-up, lock, limits, equal answers | API-AUTH, API-RL-03, 05 | TOTP can be phished; no recovery flow |
| API3 Broken object property level authorization | Fixed response and request models per role | API-PII-06, 07, API-AUTHZ-08 | - |
| API4 Unrestricted resource consumption | Limits, body size, page size, connection pool | API-RL, API-IN-05 | Single process only |
| API5 Broken function level authorization | Access matrix, tested in both directions | API-AUTHZ-01..03 | - |
| API6 Unrestricted access to sensitive business flows | Step-up, two-person rule, reserved units | API-AUTHZ-10..12 | No bot detection |
| API7 Server side request forgery | No endpoint fetches an address that a user supplies | Code review | - |
| API8 Security misconfiguration | Strict headers, no debug output, unprivileged read-only containers | API-IN-06, E2E-P5-01, API-ZAP-01, REPO-04, 05, 17 | HTTP only (local) |
| API9 Improper inventory management | Every route must be in the matrix | API-AUTHZ-01 | API documentation is openly readable on the local port |
| API10 Unsafe consumption of APIs | Provider message is verified, validated and never sufficient alone | API-HOOK-01..11 | - |

### Selected OWASP ASVS 5.0 requirements

Requirement numbers refer to version 5.0.0. "Shown" means that a lab test demonstrates the behaviour; it is not a
verification against the standard.

| Requirement | Subject | Lab result |
|---|---|---|
| 1.2.4 | Parameterised database queries | Shown (API-AUTH-15, API-IN-04, Semgrep rule) |
| 2.3.4, 2.3.5 | Locking of limited quantities; multi-user approval | Shown (API-AUTHZ-12; API-AUTHZ-10) |
| 3.3.1, 3.3.3, 3.3.4 | Cookie attributes and prefix | Shown (API-AUTH-04) |
| 3.4.1 | HSTS | **Not met**: local HTTP only |
| 3.5.1 | Requests come from the application itself | Shown (API-AUTH-16..18) |
| 4.1.3 | Client cannot override proxy headers | Shown (API-RL-06) |
| 6.2.2, 6.2.3 | Users can change their password | **Not met**: fixed demo accounts |
| 6.3.8 | Accounts cannot be guessed from answers | Shown for text and status (API-AUTH-03); timing is handled in code but not measured |
| 6.5.1 | One-time codes usable once | Shown (API-AUTH-02, 10) |
| 6.5.5 | TOTP lifetime at most 30 seconds | **Deviation**: one step either side is accepted, so up to 90 seconds |
| 7.2.4 | New session token at authentication | Shown for the one-time code (API-AUTH-09); a second sign-in keeps the older session until it expires |
| 7.3.1, 7.3.2 | Inactivity and absolute session limits | Shown (API-AUTH-05, 06) |
| 7.4.1, 7.4.2 | Session ends at sign-out and when the account is disabled | Shown (API-AUTH-07, 14) |
| 7.4.5 | Administrators can end sessions | **Not met**: no user administration in the API |
| 7.5.3 | Further authentication before sensitive operations | Shown (API-AUTHZ-03) |
| 8.2.1, 8.2.2, 8.2.3 | Function, object and field access | Shown (API-AUTHZ, API-RLS, API-PII-06, 07) |
| 8.4.1 | Cross-tenant controls | Shown (API-AUTHZ-05, 06) |
| 11.3.2, 11.3.3 | Approved authenticated encryption | Shown (API-PII-01, 02) |
| 13.2.2, 13.3.2 | Least privilege for service accounts and secrets | Shown (API-RLS-04, 05; E2E-P5-13, 14) |
| 14.2.6, 14.3.2 | Minimum data; no caching | Shown (API-PII-06; API-IN-06) |
| 16.3.1, 16.3.2 | Sign-ins and refused access are logged | Shown (API-AUD-01) |
| 16.4.2, 16.4.3 | Logs protected; sent to a separate system | Protected: shown in part (API-AUD). Separate system: **not met** (Module 10) |
| 16.5.1, 16.5.4 | Generic errors; last-resort handler | Shown (API-PII-09, 11) |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| API | Python 3.13, FastAPI 0.168.1, psycopg 3.3.10, argon2-cffi 25.1.0, cryptography 51.0.1 |
| Database | PostgreSQL 18.7; every test gets its own copy of a migrated and seeded database |
| Portal | React 19.3.1, TypeScript 7.1.2, ethers 6.18.0, Vite 8.4.6, Tailwind CSS 4.3.5; Vitest 5.1.2; Node 24.24.0; nginx 1.30.6 |
| Scanner | OWASP ZAP 2.17.1, passive only, local Compose network only |
| Clock | Controllable in the tests, so timeouts are checked without waiting |
| Faster test setting | Tests use cheap password hashing; API-AUTH-19 checks the production parameters |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-29. The sandbox images were built from temporary copies of the Dockerfiles that add the sandbox proxy's certificate |

Reproduce with Docker only:

```bash
docker compose --profile tests run --rm --build tests backend   # API tests against PostgreSQL
docker compose up -d --build --wait                             # stack; the portal build runs the portal tests
docker compose run --rm portal-e2e                              # end to end through the portal
docker compose run --rm demo-accounts                           # accounts for http://127.0.0.1:8080
```

With Bash: `make e2e-phase5`, `make mutation-api`, `make zap`.

## 9. Security Test Cases

Evidence files are in [`docs/reports/phase-5-evidence/`](../docs/reports/phase-5-evidence/): **P** =
[pytest-module09.txt](../docs/reports/phase-5-evidence/pytest-module09.txt), **E** =
[e2e-phase5.txt](../docs/reports/phase-5-evidence/e2e-phase5.txt), **U** =
[portal-tests.txt](../docs/reports/phase-5-evidence/portal-tests.txt), **M** =
[api-mutation-check.txt](../docs/reports/phase-5-evidence/api-mutation-check.txt), **Z** =
[zap-passive.txt](../docs/reports/phase-5-evidence/zap-passive.txt).

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| API-AUTH-01/02 | One-time codes follow RFC 6238; used steps refused | TM-036 | RFC vectors | Codes equal; reuse refused | As expected | P | Pass | Passkeys for staff |
| API-AUTH-03 | Unknown user, wrong password and locked account look the same | TM-036 | - | Identical 401 | As expected | P | Pass | - |
| API-AUTH-04 | Cookie attributes; only a hash is stored | TM-036 | Sign-in | `__Host-`, HttpOnly, Secure, SameSite=Strict | As expected | P | Pass | - |
| API-AUTH-05/06 | **Session expiration**: idle and absolute | TM-036 | Clock moved | 401 after 15 min idle or 8 h | As expected | P | Pass | - |
| API-AUTH-07..09 | Sign-out here and everywhere; code replaces the token | TM-036 | Several sessions | Old tokens refused | As expected | P | Pass | - |
| API-AUTH-10/11 | Code cannot be replayed; step-up expires | TM-036 | Used code; +10 min | Refused; asked again | As expected | P | Pass | - |
| API-AUTH-12/13 | Lock after ten failures; password does not reset the counter | TM-036 | - | Locked 15 min | As expected | P | Pass | Alert on locks (Module 10) |
| API-AUTH-14 | Disabled account loses access and cannot return | TM-036 | Account disabled | 401 both ways | As expected | P | Pass | - |
| API-AUTH-15..18 | Invented tokens, missing or foreign CSRF token, foreign origin | TM-036, TM-047 | - | Refused | As expected | P | Pass | - |
| API-AUTH-19 | Production password hashing parameters | TM-036 | - | Argon2id, 64 MiB, 3 rounds | As expected | P | Pass | Review yearly |
| API-AUTHZ-01/02 | **Administrative endpoint authorization**: routes equal the matrix; every endpoint as every role | TM-035 | 6 roles | Only listed roles pass | 150 calls as expected | P | Pass | - |
| API-AUTHZ-03 | Sensitive functions need a recent code | TM-035 | No step-up | `mfa_required` | 11 of 11 | P | Pass | - |
| API-AUTHZ-04 | **Cross-account isolation** | TM-034 | Same and other firm | Same answer as for a missing record | As expected | P | Pass | - |
| API-AUTHZ-05/06 | **Cross-organization isolation** | TM-034 | Two firms | Only the own firm | As expected | P | Pass | - |
| API-AUTHZ-07/08 | KYC cases need to know; body cannot name another investor | TM-034 | - | 403/404; 422 | As expected | P | Pass | - |
| API-AUTHZ-09/10 | **Unauthorized asset record modifications**; second person needed | TM-035 | 5 other accounts; proposer | Refused; record unchanged | As expected | P | Pass | - |
| API-AUTHZ-11/12 | Redemption decided once, not by the investor; parallel requests cannot overdraw | TM-035 | Parallel calls | One succeeds | As expected | P | Pass | - |
| API-RLS-01..03 | No context shows nothing; missing filter shows only own rows; context ends with the transaction | TM-034 | Direct SQL as the API role | As specified | As expected | P | Pass | - |
| API-RLS-04..06 | API role cannot alter tables, policies or audit rows, or write for others | TM-047 | Direct SQL | `InsufficientPrivilege` or policy error | As expected | P | Pass | - |
| API-PII-01..04, 14 | Encryption bound to the record; rotation; bad keys refused | TM-046 | Swapped values | Decryption fails | As expected | P | Pass | Key in an HSM |
| API-PII-05, 12, 13 | No plaintext in any table or the audit log; old rows encrypted | TM-046 | Whole database searched | Nothing found | As expected | P | Pass | Destroy backups made before the migration |
| API-PII-06..08 | **Sensitive data exposure**: fields per role; reveal needs a reason, is audited and limited | TM-046 | All roles | Masked or absent | As expected | P | Pass | - |
| API-PII-09..11, 15 | Errors and logs repeat no input, personal data or secret | TM-046 | Bad input, crash | Generic answer | As expected | P | Pass | - |
| API-HOOK-01, 10 | Provider result alone approves nobody | TM-012 | Valid event | Case waits for compliance | As expected | P | Pass | - |
| API-HOOK-02..05, 11 | **Invalid webhook signatures**, old or malformed time, cookie instead of signature | TM-012 | Forged events | 401 | As expected | P | Pass | - |
| API-HOOK-06..09 | Replay, later contradiction, bad schema refused; secret rotation | TM-012 | Signed events | As specified | As expected | P | Pass | - |
| API-IN-01..09 | Strict input, body limit, headers, safe settings | TM-047, TM-037 | Bad values | 422, 413 or 503 | As expected | P | Pass | - |
| API-RL-01..06 | Rate limits, bounded memory, forged address header ignored | TM-037, TM-036 | Many calls | 429 with waiting time | As expected | P | Pass | Shared store for several processes |
| API-WAL-01..04 | Wallet linked only with its own signature, once | TM-034 | Two investors | As specified | As expected | P | Pass | - |
| API-AUD-01..05, 07, 08 | Operations and refusals recorded; change and deletion detected; parallel writers | TM-039 | Owner edits rows | Break found at the entry | As expected | P | Pass | - |
| API-AUD-06 | Removal of the newest entries | TM-039 | Owner deletes the tail | **Not detected** (documented limit) | As expected | P | Pass (shows the limit) | Anchor the head hash (Module 10) |
| API-UI-01..07 | Notice on every page, step-up dialog, data shown as text, nothing in web storage, exact text signed | TM-006, TM-036 | Portal components | As specified | As expected | U | Pass | - |
| E2E-P5-01..12 | The same rules on the running stack, through the web server | All | Stack up | As specified | As expected | E | Pass | - |
| E2E-P5-13..15 | API container has no owner password; restricted account; clean logs | TM-047, TM-046 | Stack up | As specified | As expected | E | Pass | - |
| API-MUT-01..24 | Each control switched off once must fail a test | All | Copy of the code | Killed | 24 of 24 killed | M | Pass | - |
| API-ZAP-01 | Passive scan of portal and API | TM-036 | Stack up | No medium or high alert | 0 medium or high, 3 informational | Z | Pass | - |
| API-BURP-01 | Manual review with Burp Suite | All | Stack up | - | **Not executed** | - | **Not run** | See the checklist below |

**API-BURP-01, checklist for a manual review of the local portal only** (`http://127.0.0.1:8080`, demo accounts). It
needs a person with Burp Suite and was not done in this phase:

1. Proxy a session of `ada.investor` and one of `ben.investor`. Repeat each request of one with the cookie of the other.
2. Repeat each `/admin/` request of `issuer.one` with an investor's session.
3. Send a changing request without `X-CSRF-Token`, with the token of the other session, and with a foreign `Origin`.
4. Look for differences in length and time between sign-ins with a known and an unknown user name.
5. Confirm that responses, the HTML page and the JavaScript contain no secret, version detail or unmasked personal data.
6. Record request, response and result per item, and add them to the evidence folder.

## 10. Expected Results

- No account sees or changes a record of another investor or firm, through any endpoint or a direct query as the API's
  database role.
- An endpoint can be used only by the roles in the access matrix; an endpoint missing from it fails the tests.
- A stolen session is useless after sign-out, 15 minutes without use or 8 hours, and never enough for a sensitive
  action more than 10 minutes after the last code.
- A forged, altered, late or repeated webhook changes nothing, and a genuine one does not approve anybody.
- Personal data is readable only where a role needs it, and nowhere in tables, logs or errors.
- Switching off any of the 24 listed controls makes at least one test fail.

## 11. Actual Results

Executed on 2026-12-29 in the cloud sandbox. See [PROGRESS.md §3e](../PROGRESS.md) for the whole project.

| Suite | Result |
|---|---|
| Module 09 API tests (pytest, PostgreSQL 18.7) | **153 passed**, 0 failed |
| Portal unit tests (Vitest) | **15 passed**, 0 failed |
| End to end through the portal (E2E-P5-01..15) | **15 passed**, 0 failed |
| Control-removal check (API-MUT-01..24) | **24 of 24 killed**; the first run was 23 of 24, see finding 1 |
| OWASP ZAP 2.17.1 passive scan (API-ZAP-01) | 0 high, 0 medium, 0 low, 3 informational alert types |
| Browser run (Chromium) | Session cookie not readable by script; no content-policy error; a firm administrator sees only the own firm's investors |
| `npm audit` of the locked portal dependencies | 0 known vulnerabilities |
| Burp Suite manual review (API-BURP-01) | **Not executed** |

Findings during development (real, not staged):

1. **A missing test, found by removing controls.** Nothing failed when the check that refuses sign-in to a disabled
   account was removed. The control worked, but nothing protected it. API-AUTH-14 now covers it.
2. **Default error handling leaks.** The framework's standard answer to invalid input repeats that input, for example
   a rejected document number. An unhandled exception would have written SQL parameters into the server log. Both are
   replaced by generic messages with a request number.
3. **A correct password must not reset the failure counter.** Otherwise somebody who knows the password can guess
   one-time codes without ever being locked out (API-AUTH-13).
4. **A hash chain does not protect its end.** Deleting the newest entries leaves a shorter but valid chain. The test
   API-AUD-06 records this limit, and the auditor's page says so.
5. **Two checks were wrong, not the product.** The first end-to-end container check reported a public key id of the
   Python base image as a secret, and the new Semgrep rule matched a comment. Both checks were made more precise.

## 12. Residual Risks

- **SQL injection would bypass the tenant rules.** The API role sets its own context, so injected SQL could too. RLS
  protects against forgotten filters only.
- **The data key is on the same host as the database.** Whoever controls the host reads everything.
- **TOTP can be phished** in real time, and codes are accepted for up to 90 seconds.
- **Account lock as a nuisance attack.** Knowing a user name is enough to lock that user out for 15 minutes.
- **All browsers share one address behind the portal's proxy**, so the per-address sign-in limit applies to the whole
  portal together.
- **Rate limits live in one process** and restart empty.
- **No password change, recovery or user administration.** A real system needs them, and they are common weak points.
- **Audit log:** the newest entries can be removed by the database owner without a trace until an external anchor
  exists; no alerting yet (CTL-28, CTL-29, CTL-40, Module 10).
- **No retention rule** for KYC data. Rejected cases stay in the database.
- TM-037 is at its target rating. TM-012, TM-034..TM-036, TM-046 and TM-047 stay above target in the register until
  monitoring and the audit anchor exist.

## 13. Financial Institution Implications

- Ask vendors **where tenant isolation is enforced** and for a test that shows what happens when a developer forgets it.
- Review the **access matrix** like an entitlement list: owner, regular review, and one version that both people and
  tests read.
- Treat messages from a KYC provider as **evidence, not a decision**, and keep the decision with a named person.
- Keep the **database owner account away from the serving application**, and personal-data keys away from the database.
- Make access to full personal data an **event with a reason**, so that privacy reviews have something to look at.
- Ask for **control-removal results**, not only for a list of passed tests.

## 14. References

- OWASP API Security Top 10 (2023), https://owasp.org/API-Security/editions/2023/en/0x11-t10/
- OWASP Application Security Verification Standard 5.0.0, https://github.com/OWASP/ASVS
- RFC 6238 (TOTP), RFC 9106 (Argon2), RFC 2104 (HMAC); NIST SP 800-38D (GCM); NIST SP 800-63B (session limits)
- PostgreSQL documentation, row security policies, https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- OWASP ZAP passive scan, https://www.zaproxy.org/docs/
- Lab: [ADR-0017](../docs/architecture/adr/ADR-0017-api-security-architecture.md),
  [ADR-0018](../docs/architecture/adr/ADR-0018-rate-limiting-without-redis.md), [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/09-web-api-security.md](../docs/articles/09-web-api-security.md) (300-500 words, length checked by
REPO-11).
