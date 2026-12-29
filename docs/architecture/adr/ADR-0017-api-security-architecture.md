# ADR-0017 API security: server-side sessions, row-level security, file-based secrets

- Status: Accepted (2026-12-29, Phase 5)

**Context.** TM-012, TM-034..TM-037, TM-046, TM-047. Phase 5 adds an investor portal and an administrative API for
six roles in several organisations. The most common API failures are missing object checks and missing function
checks, both of which happen when each handler has to remember its own rule.

**Decision.**

1. **Sessions live on the server.** The browser holds a random 256-bit token in a `__Host-` cookie (HttpOnly,
   Secure, SameSite=Strict); the database holds only its SHA-256 hash. Self-contained tokens (JWT) were rejected:
   sign-out, account disabling and role changes must work at once. Idle limit 15 minutes, absolute limit 8 hours.
2. **Simulated MFA as a step-up.** Operations that change data need a one-time code (TOTP) confirmed in the last
   10 minutes. The session token is replaced at that moment. A code works once per account.
3. **Function access is declared, not coded.** Every route carries `Access(roles, mfa)`. A test compares all routes
   with `09-web-api-security/access-matrix.yaml` in both directions, so an undeclared route fails the build.
4. **Object and tenant access is enforced by PostgreSQL.** The API connects as `rwa_app`, which owns nothing and
   cannot bypass row-level security. Each transaction carries the caller's role, organisation and investor id. A
   query without a tenant filter returns only permitted rows, and a missing context returns none.
5. **Personal data is encrypted in the application** (AES-256-GCM, key id for rotation). Table, column and record id
   are bound into each value, so a value copied to another row does not decrypt.
6. **Secrets are generated on first start** into a Docker volume and passed as files, never as environment
   variables. Only the one-shot `migrate` service receives the database owner's password.
7. **One origin.** nginx serves the portal and proxies `/api`, so no CORS rule is needed. State-changing requests
   need a CSRF token bound to the session and, if the browser sends an `Origin`, a listed one.
8. **Two-person rule.** Changes to asset records need a second issuer operator. A KYC provider's webhook records a
   result but never approves a case.

**Consequences.** Revocation is immediate, at the price of one database read per request. Row-level security protects
against forgotten filters, **not** against SQL injection: injected SQL could set the context itself, so
parameterised queries and the Semgrep rule `rwa-lab-sql-built-from-data` stay necessary. The data key is on the same
host as the database; a production system would keep it in an HSM or a managed key service. TOTP can be phished in
real time; passkeys (WebAuthn) would be the choice for staff.
