# Portals

React, TypeScript, ethers.js and Tailwind CSS. One application shows the view for the signed-in role: investor, firm
administrator, issuer, compliance, custodian or auditor. Security design and tests: [Module 09](../09-web-api-security/README.md).
The Security Monitoring Dashboard follows in Phase 6.

| Path | Content |
|---|---|
| `src/api.ts` | API calls, CSRF token and session state (in memory only, never in web storage) |
| `src/wallet.ts` | Proof of wallet control: signs only the exact text the portal expects, with a throw-away key |
| `src/views.tsx`, `src/ui.tsx` | Role views and shared elements |
| `nginx.conf` | Static files, strict content security policy, proxy to the API on the same origin |
| `Dockerfile` | Digest-pinned Node build (type check, build and tests) and unprivileged nginx |

The portal hides what a role cannot use, but only for convenience: every rule is enforced by the API and the database.

```bash
docker compose up -d --build --wait       # portal on http://127.0.0.1:8080
docker compose run --rm demo-accounts     # fictional accounts, generated passwords, current one-time codes
make test-portal                          # on the host, needs Node.js 22.12 or later
```
