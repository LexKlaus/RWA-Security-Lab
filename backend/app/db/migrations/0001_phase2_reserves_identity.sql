-- RWA Security Lab - Phase 2 schema (Modules 02 and 03). All data is fictional.
-- Applied by `python -m app.db migrate`. Each migration runs once, inside a transaction.

-- ---------------------------------------------------------------- Module 02: assets and custody
CREATE TABLE assets (
    code                    text PRIMARY KEY CHECK (code LIKE 'SIM-%'),
    name                    text NOT NULL,
    issuer_name             text NOT NULL,
    maturity                timestamptz NOT NULL,
    coupon_bps              integer NOT NULL CHECK (coupon_bps >= 0),
    eligible                boolean NOT NULL,
    haircut_bps             integer NOT NULL CHECK (haircut_bps BETWEEN 0 AND 9999),
    reference_price_pct_e4  bigint NOT NULL CHECK (reference_price_pct_e4 > 0)
);

-- What the issuer expects the custodian to hold (the issuer's own book).
CREATE TABLE custody_book (
    position_code  text PRIMARY KEY,
    asset_code     text NOT NULL REFERENCES assets(code),
    account_code   text NOT NULL,
    quantity       numeric(38, 0) NOT NULL CHECK (quantity > 0)
);

CREATE TABLE custodian_statements (
    statement_id    text PRIMARY KEY,
    custodian_code  text NOT NULL,
    as_of           timestamptz NOT NULL,
    received_at     timestamptz NOT NULL DEFAULT now()
);

-- Statement lines are stored as received. There is deliberately NO unique constraint on position_code: a
-- duplicated line must be kept so reconciliation can flag it (TM-005), not silently dropped by the database.
CREATE TABLE custodian_positions (
    statement_id   text NOT NULL REFERENCES custodian_statements(statement_id),
    line_no        integer NOT NULL,
    position_code  text NOT NULL,
    asset_code     text NOT NULL,
    account_code   text NOT NULL,
    quantity       numeric(38, 0) NOT NULL CHECK (quantity >= 0),
    market_value   numeric(78, 0) NOT NULL CHECK (market_value >= 0),
    PRIMARY KEY (statement_id, line_no)
);

CREATE TABLE reserve_attestations (
    sequence        bigint PRIMARY KEY CHECK (sequence > 0),
    statement_id    text NOT NULL REFERENCES custodian_statements(statement_id),
    custodian_id    bytea NOT NULL CHECK (length(custodian_id) = 32),
    as_of           timestamptz NOT NULL,
    record_count    integer NOT NULL CHECK (record_count > 0),
    merkle_root     bytea NOT NULL CHECK (length(merkle_root) = 32),
    eligible_value  numeric(78, 0) NOT NULL,
    signature       bytea NOT NULL CHECK (length(signature) = 65),
    status          text NOT NULL CHECK (status IN ('signed', 'submitted', 'accepted', 'rejected'))
);

-- ---------------------------------------------------------------- Module 03: investors (off-chain PII)
-- Personal data lives here only (CTL-10). Field-level encryption of legal_name, date_of_birth and identity_salt
-- is a Module 09 control; in Phase 2 the database is local and the data fictional.
CREATE TABLE investors (
    investor_id    text PRIMARY KEY CHECK (investor_id LIKE 'INV-%'),
    legal_name     text NOT NULL,
    date_of_birth  date NOT NULL,
    country_code   smallint NOT NULL,
    investor_type  text NOT NULL CHECK (investor_type IN ('professional', 'retail')),
    identity_salt  bytea NOT NULL CHECK (length(identity_salt) = 32),
    identity_ref   bytea NOT NULL UNIQUE CHECK (length(identity_ref) = 32)
);

CREATE TABLE investor_wallets (
    wallet       text PRIMARY KEY CHECK (wallet ~ '^0x[0-9a-f]{40}$'),
    investor_id  text NOT NULL REFERENCES investors(investor_id)
);

-- ---------------------------------------------------------------- register of record (CTL-42)
CREATE TABLE register_holdings (
    investor_id  text PRIMARY KEY REFERENCES investors(investor_id),
    units        numeric(78, 0) NOT NULL CHECK (units >= 0)
);

-- Applied token events, keyed by chain position, so a replayed log can never be applied twice.
CREATE TABLE register_events (
    block_number  bigint NOT NULL,
    log_index     integer NOT NULL,
    from_wallet   text NOT NULL,
    to_wallet     text NOT NULL,
    value         numeric(78, 0) NOT NULL,
    applied_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (block_number, log_index)
);

CREATE TABLE reconciliation_exceptions (
    id            bigserial PRIMARY KEY,
    run_at        timestamptz NOT NULL DEFAULT now(),
    statement_id  text,
    code          text NOT NULL,
    severity      text NOT NULL CHECK (severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'INFO')),
    ref           text NOT NULL,
    detail        text NOT NULL
);
