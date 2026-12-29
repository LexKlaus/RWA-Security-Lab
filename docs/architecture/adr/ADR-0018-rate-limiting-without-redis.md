# ADR-0018 Rate limiting in process memory, still without Redis

- Status: Accepted (2026-12-29, Phase 5). Answers the question left open in ADR-0005.

**Context.** ADR-0005 deferred Redis until Phase 5 needed it for rate limiting or session revocation. Sessions are in
PostgreSQL (ADR-0017), so only rate limiting is left. The lab runs one API process.

**Decision.** Token buckets in the memory of the API process, with a bounded number of keys. Limits exist per address
and per account for sign-in, per user for one-time codes, for access to personal data and for general use, and per
address for webhooks. The account lock (10 failures, 15 minutes) is stored in PostgreSQL and survives a restart.
`X-Forwarded-For` is ignored, because any client can send it.

**Consequences.** One service and one password fewer. The counters are lost at a restart and would not be shared
between several API processes: **a second process needs a shared store first**. Behind the portal's proxy all
browsers have one address, so the address limit is a limit for the whole portal; a real deployment has to pass the
client address from a trusted proxy. The account lock lets somebody who knows a user name lock that user out for 15
minutes; the sign-in limits slow this down but do not prevent it.
