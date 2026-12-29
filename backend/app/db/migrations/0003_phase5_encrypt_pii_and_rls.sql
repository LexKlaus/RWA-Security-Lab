-- RWA Security Lab - Phase 5: drop plaintext personal data and switch on row-level security.
-- SET NOT NULL fails, and the whole migration rolls back, if any investor row was not encrypted first.

ALTER TABLE investors
    ALTER COLUMN org_id SET NOT NULL,
    ALTER COLUMN legal_name_enc SET NOT NULL,
    ALTER COLUMN date_of_birth_enc SET NOT NULL,
    ALTER COLUMN identity_salt_enc SET NOT NULL,
    DROP COLUMN legal_name,
    DROP COLUMN date_of_birth,
    DROP COLUMN identity_salt;

-- The API sets app.role, app.org_id, app.investor_id and app.user_id for each transaction. With no context
-- every policy is false, so a forgotten context shows nothing instead of everything.
CREATE FUNCTION app_ctx(k text) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT nullif(current_setting('app.' || k, true), '')
$$;

ALTER TABLE investors            ENABLE ROW LEVEL SECURITY;
ALTER TABLE investor_wallets     ENABLE ROW LEVEL SECURITY;
ALTER TABLE wallet_challenges    ENABLE ROW LEVEL SECURITY;
ALTER TABLE register_holdings    ENABLE ROW LEVEL SECURITY;
ALTER TABLE kyc_cases            ENABLE ROW LEVEL SECURITY;
ALTER TABLE redemption_requests  ENABLE ROW LEVEL SECURITY;
ALTER TABLE assets               ENABLE ROW LEVEL SECURITY;
ALTER TABLE asset_changes        ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log            ENABLE ROW LEVEL SECURITY;

CREATE POLICY investors_read ON investors FOR SELECT USING (
    app_ctx('role') IN ('compliance_officer', 'issuer_operator')
    OR (app_ctx('role') = 'firm_admin' AND org_id = app_ctx('org_id'))
    OR (app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id')));
CREATE POLICY investors_insert ON investors FOR INSERT WITH CHECK (app_ctx('role') = 'compliance_officer');

-- Child tables follow the visibility of the investor row: the subquery is itself filtered by investors_read.
CREATE POLICY wallets_read ON investor_wallets FOR SELECT USING (
    investor_id IN (SELECT investor_id FROM investors));
CREATE POLICY wallets_insert ON investor_wallets FOR INSERT WITH CHECK (
    app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id'));
CREATE POLICY challenges_own ON wallet_challenges USING (
    app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id'));
CREATE POLICY holdings_read ON register_holdings FOR SELECT USING (
    investor_id IN (SELECT investor_id FROM investors));

-- Need to know: a firm administrator does not see KYC cases, not even for the firm's own investors.
CREATE POLICY kyc_read ON kyc_cases FOR SELECT USING (
    app_ctx('role') IN ('compliance_officer', 'kyc_webhook')
    OR (app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id')));
CREATE POLICY kyc_insert ON kyc_cases FOR INSERT WITH CHECK (
    app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id') AND status = 'submitted');
CREATE POLICY kyc_update ON kyc_cases FOR UPDATE USING (
    app_ctx('role') IN ('compliance_officer', 'kyc_webhook'))
    WITH CHECK ((app_ctx('role') = 'kyc_webhook' AND status IN ('provider_passed', 'provider_failed'))
             OR (app_ctx('role') = 'compliance_officer' AND status IN ('approved', 'rejected')));

CREATE POLICY redemptions_read ON redemption_requests FOR SELECT USING (
    app_ctx('role') = 'auditor' OR investor_id IN (SELECT investor_id FROM investors));
CREATE POLICY redemptions_insert ON redemption_requests FOR INSERT WITH CHECK (
    app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id') AND status = 'pending');
CREATE POLICY redemptions_update ON redemption_requests FOR UPDATE USING (
    status = 'pending' AND (app_ctx('role') = 'issuer_operator'
        OR (app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id'))))
    WITH CHECK ((app_ctx('role') = 'issuer_operator' AND status IN ('approved', 'rejected'))
             OR (app_ctx('role') = 'investor' AND status = 'cancelled'));

CREATE POLICY assets_read ON assets FOR SELECT USING (true);  -- reference data, no tenant data
CREATE POLICY assets_update ON assets FOR UPDATE USING (app_ctx('role') = 'issuer_operator');
CREATE POLICY changes_read ON asset_changes FOR SELECT USING (
    app_ctx('role') IN ('issuer_operator', 'auditor'));
CREATE POLICY changes_insert ON asset_changes FOR INSERT WITH CHECK (
    app_ctx('role') = 'issuer_operator' AND status = 'proposed' AND proposed_by::text = app_ctx('user_id'));
CREATE POLICY changes_update ON asset_changes FOR UPDATE USING (
    app_ctx('role') = 'issuer_operator' AND status = 'proposed' AND proposed_by::text <> app_ctx('user_id'))
    WITH CHECK (status IN ('approved', 'rejected'));

CREATE POLICY audit_insert ON audit_log FOR INSERT WITH CHECK (true);
CREATE POLICY audit_read ON audit_log FOR SELECT USING (app_ctx('role') = 'auditor');
