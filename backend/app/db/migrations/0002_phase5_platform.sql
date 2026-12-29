-- RWA Security Lab - Phase 5 schema (Module 09): organisations, accounts, sessions, KYC, redemptions, audit.
-- Tenant isolation is enforced twice: by the API and by the row-level security policies in 0003.

CREATE TABLE organisations (
    org_id  text PRIMARY KEY CHECK (org_id ~ '^ORG-[A-Z0-9-]{1,40}$'),
    name    text NOT NULL,
    kind    text NOT NULL CHECK (kind IN ('issuer', 'custodian', 'auditor', 'investor_firm'))
);

-- Encrypted copies of the personal data (CTL-26). app.db.migrate encrypts existing rows between this migration
-- and 0003, which then drops the plaintext columns.
ALTER TABLE investors
    ADD COLUMN org_id             text REFERENCES organisations(org_id),
    ADD COLUMN legal_name_enc     bytea,
    ADD COLUMN date_of_birth_enc  bytea,
    ADD COLUMN identity_salt_enc  bytea;
CREATE INDEX investors_org ON investors(org_id);

-- ---------------------------------------------------------------- accounts and sessions (CTL-21)
CREATE TABLE users (
    user_id        uuid PRIMARY KEY,
    username       text NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9.]{3,40}$'),
    password_hash  text NOT NULL,
    role           text NOT NULL CHECK (role IN ('investor', 'firm_admin', 'issuer_operator',
                                                 'compliance_officer', 'custodian_operator', 'auditor')),
    org_id         text NOT NULL REFERENCES organisations(org_id),
    investor_id    text REFERENCES investors(investor_id),
    totp_secret_enc bytea NOT NULL,
    totp_last_step bigint NOT NULL DEFAULT 0,   -- a TOTP code can be used once
    failed_logins  integer NOT NULL DEFAULT 0,
    locked_until   timestamptz,
    disabled       boolean NOT NULL DEFAULT false,
    CHECK ((role = 'investor') = (investor_id IS NOT NULL))
);

-- Only a hash of the session token is stored: reading this table does not give usable sessions.
CREATE TABLE sessions (
    token_hash    bytea PRIMARY KEY CHECK (length(token_hash) = 32),
    user_id       uuid NOT NULL REFERENCES users(user_id),
    created_at    timestamptz NOT NULL,
    last_seen_at  timestamptz NOT NULL,
    expires_at    timestamptz NOT NULL,
    mfa_at        timestamptz,
    revoked_at    timestamptz
);
CREATE INDEX sessions_user ON sessions(user_id);

-- ---------------------------------------------------------------- wallet binding (BR-02)
ALTER TABLE investor_wallets ADD COLUMN bound_at timestamptz;

CREATE TABLE wallet_challenges (
    nonce        text PRIMARY KEY,
    investor_id  text NOT NULL REFERENCES investors(investor_id),
    wallet       text NOT NULL CHECK (wallet ~ '^0x[0-9a-f]{40}$'),
    expires_at   timestamptz NOT NULL,
    used_at      timestamptz
);

-- ---------------------------------------------------------------- KYC (BR-03)
CREATE TABLE kyc_cases (
    case_id              text PRIMARY KEY CHECK (case_id ~ '^KYC-[0-9a-f]{16}$'),
    investor_id          text NOT NULL REFERENCES investors(investor_id),
    document_type        text NOT NULL CHECK (document_type IN ('passport', 'national_id')),
    document_number_enc  bytea NOT NULL,
    status               text NOT NULL CHECK (status IN ('submitted', 'provider_passed', 'provider_failed',
                                                         'approved', 'rejected')),
    submitted_at         timestamptz NOT NULL,
    provider_at          timestamptz,
    decided_at           timestamptz,
    decided_by           uuid REFERENCES users(user_id)
);
CREATE UNIQUE INDEX kyc_one_open_case ON kyc_cases(investor_id)
    WHERE status IN ('submitted', 'provider_passed');

-- Each webhook event id is accepted once (CTL-25).
CREATE TABLE webhook_events (
    event_id     text PRIMARY KEY,
    received_at  timestamptz NOT NULL
);

-- ---------------------------------------------------------------- redemption requests (BR-08)
CREATE TABLE redemption_requests (
    request_id    text PRIMARY KEY CHECK (request_id ~ '^RED-[0-9a-f]{16}$'),
    investor_id   text NOT NULL REFERENCES investors(investor_id),
    units         numeric(78, 0) NOT NULL CHECK (units > 0),
    status        text NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),
    requested_by  uuid NOT NULL REFERENCES users(user_id),
    requested_at  timestamptz NOT NULL,
    decided_by    uuid REFERENCES users(user_id),
    decided_at    timestamptz,
    CHECK (decided_by IS NULL OR decided_by <> requested_by OR status = 'cancelled')
);

-- ---------------------------------------------------------------- asset record changes: maker-checker (CTL-03)
CREATE TABLE asset_changes (
    change_id     text PRIMARY KEY CHECK (change_id ~ '^CHG-[0-9a-f]{16}$'),
    asset_code    text NOT NULL REFERENCES assets(code),
    eligible      boolean NOT NULL,
    haircut_bps   integer NOT NULL CHECK (haircut_bps BETWEEN 0 AND 9999),
    reason        text NOT NULL,
    status        text NOT NULL CHECK (status IN ('proposed', 'approved', 'rejected')),
    proposed_by   uuid NOT NULL REFERENCES users(user_id),
    proposed_at   timestamptz NOT NULL,
    decided_by    uuid REFERENCES users(user_id),
    decided_at    timestamptz,
    CHECK (decided_by IS NULL OR decided_by <> proposed_by)
);

-- ---------------------------------------------------------------- audit log (CTL-28, CTL-40: both partial)
CREATE TABLE audit_log (
    id          bigint PRIMARY KEY,
    at          timestamptz NOT NULL,
    actor       text NOT NULL,
    actor_role  text NOT NULL,
    org_id      text,
    action      text NOT NULL,
    target      text NOT NULL,
    outcome     text NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
    request_id  text NOT NULL,
    detail      jsonb NOT NULL,
    prev_hash   bytea NOT NULL,
    hash        bytea NOT NULL
);

-- jsonb_build_array gives one unambiguous text form, so moving characters between fields changes the hash.
CREATE FUNCTION audit_row_hash(r audit_log) RETURNS bytea LANGUAGE sql STABLE AS $$
    SELECT sha256(convert_to(jsonb_build_array(
        r.id, extract(epoch FROM r.at)::text, r.actor, r.actor_role, r.org_id, r.action, r.target, r.outcome,
        r.request_id, r.detail, encode(r.prev_hash, 'hex'))::text, 'UTF8'))
$$;

-- The database, not the application, sets id, prev_hash and hash. SECURITY DEFINER because the application role
-- cannot read the log. The advisory lock serialises writers, so the chain has no forks.
CREATE FUNCTION audit_chain() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE last_id bigint; last_hash bytea;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('rwa-lab-audit-chain'));
    SELECT id, hash INTO last_id, last_hash FROM audit_log ORDER BY id DESC LIMIT 1;
    NEW.id := coalesce(last_id, 0) + 1;
    NEW.prev_hash := coalesce(last_hash, decode(repeat('00', 32), 'hex'));
    NEW.hash := audit_row_hash(NEW);
    RETURN NEW;
END $$;
CREATE TRIGGER audit_chain BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_chain();

-- First broken entry, or no row when the chain is intact. Removal of the newest entries is NOT detected here;
-- that needs an external anchor (CTL-40, Module 10).
CREATE FUNCTION audit_first_break() RETURNS TABLE (id bigint) LANGUAGE sql STABLE AS $$
    SELECT a.id FROM (
        SELECT l AS rec, l.id, l.hash, l.prev_hash,
               lag(l.hash) OVER (ORDER BY l.id) AS expected_prev, lag(l.id) OVER (ORDER BY l.id) AS previous_id
        FROM audit_log l
    ) a
    WHERE a.hash <> audit_row_hash(a.rec)
       OR a.prev_hash <> coalesce(a.expected_prev, decode(repeat('00', 32), 'hex'))
       OR a.id <> coalesce(a.previous_id, 0) + 1
    ORDER BY a.id LIMIT 1
$$;

-- Pin the search_path of the SECURITY DEFINER function to the schema it was created in.
DO $$ BEGIN
    EXECUTE format('ALTER FUNCTION audit_chain() SET search_path = %I, pg_temp', current_schema());
END $$;
