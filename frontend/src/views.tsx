import { useState, type FormEvent } from "react";
import {
  call, type Asset, type AssetChange, type AuditCheck, type AuditEntry, type Holding, type Investor, type KycCase,
  type KycReveal, type Position, type Redemption, type Session,
} from "./api";
import { readUnits, showBps, showDate, showTime, showUnits } from "./format";
import { Id, Note, Panel, Status, Table, useAction, useLoad, type Column } from "./ui";
import { browserWallet, checkChallenge, hasBrowserWallet, temporaryWallet, type LabSigner } from "./wallet";

type Props = { session: Session };

/** Reads a form's text fields. Values are validated again by the API; the browser checks are only a convenience. */
function fields(e: FormEvent<HTMLFormElement>): Record<string, string> {
  e.preventDefault();
  return Object.fromEntries([...new FormData(e.currentTarget)].map(([k, v]) => [k, String(v).trim()]));
}

const redemptionColumns: Column<Redemption>[] = [
  { head: "Request", cell: (r) => <Id>{r.request_id}</Id> },
  { head: "Investor", cell: (r) => r.investor_id },
  { head: "Requested", cell: (r) => showTime(r.requested_at) },
  { head: "Units", right: true, cell: (r) => showUnits(r.units) },
  { head: "Status", cell: (r) => <Status value={r.status} /> },
];
const investorColumns: Column<Investor>[] = [
  { head: "Investor", cell: (i) => i.investor_id },
  { head: "Name", cell: (i) => i.legal_name ?? "Not shown" },
  { head: "Firm", cell: (i) => i.org_id },
  { head: "Country", cell: (i) => i.country_code },
  { head: "Type", cell: (i) => i.investor_type },
];
const assetColumns: Column<Asset>[] = [
  { head: "Code", cell: (a) => <Id>{a.code}</Id> },
  { head: "Bond", cell: (a) => a.name },
  { head: "Maturity", cell: (a) => showDate(a.maturity) },
  { head: "Haircut", right: true, cell: (a) => showBps(a.haircut_bps) },
  { head: "Counts as reserve", cell: (a) => (a.eligible ? "Yes" : "No") },
];

// ------------------------------------------------------------------ investor

export function InvestorView({ session }: Props) {
  const id = session.investor_id!;
  const holding = useLoad<Holding>(`/investors/${id}/holding`);
  const redemptions = useLoad<Redemption[]>("/redemptions");
  const cases = useLoad<KycCase[]>("/kyc-cases");
  const redeem = useAction();
  const kyc = useAction();
  const h = holding.data;
  const refresh = () => { holding.reload(); redemptions.reload(); };
  return (
    <>
      <Panel title="Holding" hint="Units recorded for you in the off-chain register. One unit is one unit of fictional face value.">
        {holding.error && <p role="alert" className="text-sm text-red-700">{holding.error}</p>}
        {h && (
          <dl className="grid gap-4 sm:grid-cols-3">
            {([["Registered", h.units], ["In redemption", h.pending_redemption_units], ["Available", h.available_units]] as const)
              .map(([label, value]) => (
                <div key={label}>
                  <dt className="text-sm text-muted">{label}</dt>
                  <dd className="text-2xl font-semibold tabular-nums">{showUnits(value)}</dd>
                </div>
              ))}
          </dl>
        )}
      </Panel>
      <Panel title="Redemption requests" hint="The issuer decides each request. Settlement on the simulated chain needs further approvals.">
        <form className="mb-5 flex flex-wrap items-end gap-3" onSubmit={(e) => {
          const form = e.currentTarget;
          const units = readUnits(fields(e).units ?? "");
          void redeem.run(async () => {
            if (!units) throw new Error("Enter a positive amount with at most 6 decimals.");
            const r = await call<Redemption>("POST", "/redemptions", { units });
            form.reset();
            refresh();
            return `Requested ${showUnits(r.units)} units.`;
          });
        }}>
          <label className="label">Units to redeem<input name="units" className="field" inputMode="decimal" required /></label>
          <button className="btn" disabled={redeem.busy}>Request redemption</button>
        </form>
        <Note note={redeem.note} />
        <Table rows={redemptions.data} error={redemptions.error} id={(r) => r.request_id} empty="No requests yet."
          columns={[...redemptionColumns, {
            head: "Action", cell: (r) => r.status === "pending" && (
              <button className="btn-quiet" disabled={redeem.busy} onClick={() => void redeem.run(async () => {
                await call("POST", `/redemptions/${r.request_id}/cancel`);
                refresh();
                return "Request cancelled.";
              })}>Cancel request</button>
            ),
          }]} />
      </Panel>
      <Panel title="Identity check (KYC)" hint="Use an invented document number. It is encrypted before it is stored and shown masked afterwards.">
        <form className="mb-5 flex flex-wrap items-end gap-3" onSubmit={(e) => {
          const form = e.currentTarget;
          const body = fields(e);
          void kyc.run(async () => {
            await call("POST", "/kyc-cases", body);
            form.reset();
            cases.reload();
            return "Submitted for checking.";
          });
        }}>
          <label className="label">Document
            <select name="document_type" className="field"><option value="passport">Passport</option><option value="national_id">National ID</option></select>
          </label>
          <label className="label">Invented number<input name="document_number" className="field" pattern="[A-Z0-9\-]{5,30}"
            title="5 to 30 capital letters, digits or hyphens" autoComplete="off" required /></label>
          <button className="btn" disabled={kyc.busy}>Submit document</button>
        </form>
        <Note note={kyc.note} />
        <Table rows={cases.data} error={cases.error} id={(c) => c.case_id} empty="No KYC case yet." columns={kycColumns} />
      </Panel>
      <Wallets investorId={id} wallets={h?.wallets ?? []} onLinked={holding.reload} />
    </>
  );
}

const kycColumns: Column<KycCase>[] = [
  { head: "Case", cell: (c) => <Id>{c.case_id}</Id> },
  { head: "Document", cell: (c) => `${c.document_type.replace("_", " ")} ${c.document_number_masked}` },
  { head: "Submitted", cell: (c) => showTime(c.submitted_at) },
  { head: "Status", cell: (c) => <Status value={c.status} /> },
];

function Wallets({ investorId, wallets, onLinked }: { investorId: string; wallets: string[]; onLinked: () => void }) {
  const link = useAction();
  const connect = (open: () => Promise<LabSigner> | LabSigner) => void link.run(async () => {
    const signer = await open();
    const ch = await call<{ nonce: string; message: string }>("POST", "/wallets/challenge", { wallet: signer.address });
    checkChallenge(ch.message, signer.address, investorId, ch.nonce);
    await call("POST", "/wallets", { nonce: ch.nonce, signature: await signer.sign(ch.message) });
    onLinked();
    return `Linked ${signer.address}.`;
  });
  return (
    <Panel title="Wallets" hint="Linking proves control of an address with one signature. It moves nothing, and the wallet can receive tokens only after on-chain registration.">
      {wallets.length > 0 && <ul className="mb-4 space-y-1">{wallets.map((w) => <li key={w} className="overflow-x-auto"><Id>{w}</Id></li>)}</ul>}
      <div className="flex flex-wrap gap-2">
        <button className="btn" disabled={link.busy} onClick={() => { const w = temporaryWallet(); connect(() => w); }}>Link a temporary lab wallet</button>
        {hasBrowserWallet() && <button className="btn-quiet" disabled={link.busy} onClick={() => connect(browserWallet)}>Link my browser wallet</button>}
      </div>
      <Note note={link.note} />
    </Panel>
  );
}

// ------------------------------------------------------------------ investor firm

export function FirmView() {
  const investors = useLoad<Investor[]>("/investors");
  const redemptions = useLoad<Redemption[]>("/redemptions");
  return (
    <>
      <Panel title="Investors of this firm"><Table rows={investors.data} error={investors.error} columns={investorColumns} id={(i) => i.investor_id} empty="No investors registered." /></Panel>
      <Panel title="Their redemption requests"><Table rows={redemptions.data} error={redemptions.error} columns={redemptionColumns} id={(r) => r.request_id} empty="No requests yet." /></Panel>
    </>
  );
}

// ------------------------------------------------------------------ issuer

function Decide({ busy, onDecide }: { busy: boolean; onDecide: (d: "approve" | "reject") => void }) {
  return (
    <div className="flex gap-2">
      <button className="btn-quiet" disabled={busy} onClick={() => onDecide("approve")}>Approve</button>
      <button className="btn-quiet" disabled={busy} onClick={() => onDecide("reject")}>Reject</button>
    </div>
  );
}

export function IssuerView({ session }: Props) {
  const redemptions = useLoad<Redemption[]>("/redemptions");
  const assets = useLoad<Asset[]>("/admin/assets");
  const changes = useLoad<AssetChange[]>("/admin/asset-changes");
  const decide = useAction();
  const change = useAction();
  return (
    <>
      <Panel title="Redemption requests" hint="Approval here is the off-chain decision only.">
        <Note note={decide.note} />
        <Table rows={redemptions.data} error={redemptions.error} id={(r) => r.request_id} empty="Nothing to decide."
          columns={[...redemptionColumns, {
            head: "Decision", cell: (r) => r.status === "pending" && (
              <Decide busy={decide.busy} onDecide={(decision) => void decide.run(async () => {
                const x = await call<Redemption>("POST", `/admin/redemptions/${r.request_id}/decision`, { decision });
                redemptions.reload();
                return `Request ${x.status}.`;
              })} />
            ),
          }]} />
      </Panel>
      <Panel title="Asset register"><Table rows={assets.data} error={assets.error} columns={assetColumns} id={(a) => a.code} empty="No assets." /></Panel>
      <Panel title="Changes to asset records" hint="One person proposes, a different person decides.">
        <form className="mb-5 grid items-end gap-3 sm:grid-cols-5" onSubmit={(e) => {
          const form = e.currentTarget;
          const f = fields(e);
          void change.run(async () => {
            await call("POST", `/admin/assets/${encodeURIComponent(f.code ?? "")}/changes`, {
              eligible: f.eligible === "yes", haircut_bps: Math.round(Number(f.haircut) * 100), reason: f.reason,
            });
            form.reset();
            changes.reload();
            return "Change proposed. A colleague has to decide.";
          });
        }}>
          <label className="label">Asset<select name="code" className="field">{assets.data?.map((a) => <option key={a.code}>{a.code}</option>)}</select></label>
          <label className="label">Haircut in %<input name="haircut" type="number" min="0" max="99.99" step="0.01" className="field" required /></label>
          <label className="label">Counts as reserve<select name="eligible" className="field"><option value="yes">Yes</option><option value="no">No</option></select></label>
          <label className="label">Reason<input name="reason" className="field" minLength={5} maxLength={200} required /></label>
          <button className="btn" disabled={change.busy}>Propose change</button>
        </form>
        <Note note={change.note} />
        <Table rows={changes.data} error={changes.error} id={(c) => c.change_id} empty="No changes proposed."
          columns={[
            { head: "Asset", cell: (c) => <Id>{c.asset_code}</Id> },
            { head: "New haircut", right: true, cell: (c) => showBps(c.haircut_bps) },
            { head: "Reserve", cell: (c) => (c.eligible ? "Yes" : "No") },
            { head: "Reason", cell: (c) => c.reason },
            { head: "Proposed by", cell: (c) => c.proposed_by },
            { head: "Status", cell: (c) => <Status value={c.status} /> },
            {
              head: "Decision", cell: (c) => c.status === "proposed" && (c.proposed_by === session.username
                ? <span className="text-muted">Needs a colleague</span>
                : <Decide busy={change.busy} onDecide={(decision) => void change.run(async () => {
                    const x = await call<AssetChange>("POST", `/admin/asset-changes/${c.change_id}/decision`, { decision });
                    changes.reload();
                    assets.reload();
                    return `Change ${x.status}.`;
                  })} />),
            },
          ]} />
      </Panel>
    </>
  );
}

// ------------------------------------------------------------------ compliance

export function ComplianceView() {
  const cases = useLoad<KycCase[]>("/kyc-cases");
  const investors = useLoad<Investor[]>("/investors");
  const decide = useAction();
  const register = useAction();
  const [revealed, setRevealed] = useState<KycReveal | null>(null);
  const [reason, setReason] = useState("");
  return (
    <>
      <Panel title="KYC cases" hint="A case can be approved only after the provider reported a pass. Showing personal data needs a reason and is recorded in the audit log.">
        <label className="label mb-4 max-w-md">Reason for showing personal data
          <input className="field" value={reason} onChange={(e) => setReason(e.target.value)} minLength={5} maxLength={200} />
        </label>
        <Note note={decide.note} />
        {revealed && (
          <div className="my-4 rounded border border-line bg-paper p-4 text-sm">
            <p>{revealed.legal_name}, born {revealed.date_of_birth}, document {revealed.document_number}</p>
            <button className="btn-quiet mt-3" onClick={() => setRevealed(null)}>Hide</button>
          </div>
        )}
        <Table rows={cases.data} error={cases.error} id={(c) => c.case_id} empty="No KYC cases."
          columns={[{ head: "Investor", cell: (c) => c.investor_id }, ...kycColumns, {
            head: "Action", cell: (c) => (
              <div className="flex flex-wrap gap-2">
                <button className="btn-quiet" disabled={decide.busy || reason.trim().length < 5} onClick={() => void decide.run(async () => {
                  setRevealed(await call<KycReveal>("POST", `/admin/kyc-cases/${c.case_id}/reveal`, { reason }));
                  return "Personal data shown. This access was recorded.";
                })}>Show data</button>
                {["submitted", "provider_passed", "provider_failed"].includes(c.status) && (
                  <Decide busy={decide.busy} onDecide={(decision) => void decide.run(async () => {
                    const x = await call<KycCase>("POST", `/admin/kyc-cases/${c.case_id}/decision`, { decision });
                    cases.reload();
                    return `Case ${x.status}.`;
                  })} />
                )}
              </div>
            ),
          }]} />
      </Panel>
      <Panel title="Register an investor" hint="Invented people only. Names and birth dates are stored encrypted.">
        <form className="grid items-end gap-3 sm:grid-cols-3" onSubmit={(e) => {
          const form = e.currentTarget;
          const f = fields(e);
          void register.run(async () => {
            const i = await call<Investor>("POST", "/admin/investors", { ...f, country_code: Number(f.country_code) });
            form.reset();
            investors.reload();
            return `Registered ${i.investor_id}.`;
          });
        }}>
          <label className="label">Investor id<input name="investor_id" className="field" pattern="INV-[0-9]{4,10}" placeholder="INV-0100" required /></label>
          <label className="label">Firm<input name="org_id" className="field" pattern="ORG-[A-Z0-9\-]+" placeholder="ORG-FIRM-A" required /></label>
          <label className="label">Invented name<input name="legal_name" className="field" maxLength={100} autoComplete="off" required /></label>
          <label className="label">Birth date<input name="date_of_birth" type="date" className="field" required /></label>
          <label className="label">Country<select name="country_code" className="field"><option value="901">Examplia</option><option value="902">Sampleland</option><option value="999">Restrictia (blocked)</option></select></label>
          <label className="label">Type<select name="investor_type" className="field"><option value="professional">Professional</option><option value="retail">Retail</option></select></label>
          <button className="btn" disabled={register.busy}>Register investor</button>
        </form>
        <Note note={register.note} />
      </Panel>
      <Panel title="Investors"><Table rows={investors.data} error={investors.error} columns={investorColumns} id={(i) => i.investor_id} empty="No investors." /></Panel>
    </>
  );
}

// ------------------------------------------------------------------ custodian and auditor

export function CustodianView() {
  const positions = useLoad<Position[]>("/admin/custody-positions");
  const assets = useLoad<Asset[]>("/admin/assets");
  return (
    <>
      <Panel title="Custody positions" hint="The simulated bonds that back the token.">
        <Table rows={positions.data} error={positions.error} id={(p) => p.position_code} empty="No positions." columns={[
          { head: "Position", cell: (p) => <Id>{p.position_code}</Id> },
          { head: "Asset", cell: (p) => <Id>{p.asset_code}</Id> },
          { head: "Account", cell: (p) => <Id>{p.account_code}</Id> },
          { head: "Face value", right: true, cell: (p) => BigInt(p.quantity).toLocaleString("en-US") },
        ]} />
      </Panel>
      <Panel title="Asset register"><Table rows={assets.data} error={assets.error} columns={assetColumns} id={(a) => a.code} empty="No assets." /></Panel>
    </>
  );
}

export function AuditorView() {
  const log = useLoad<AuditEntry[]>("/admin/audit?limit=100");
  const redemptions = useLoad<Redemption[]>("/redemptions");
  const verify = useAction();
  return (
    <>
      <Panel title="Audit log" hint="The latest 100 entries. Each entry contains the hash of the one before, so a changed or removed entry breaks the chain. Removal of the newest entries is not detected yet.">
        <div className="mb-4 flex flex-wrap gap-2">
          <button className="btn" disabled={verify.busy} onClick={() => void verify.run(async () => {
            const r = await call<AuditCheck>("GET", "/admin/audit/verify");
            if (!r.intact) throw new Error(`The chain is broken at entry ${r.first_broken_id}.`);
            return `Checked ${r.entries} entries. The chain is intact.`;
          })}>Check the hash chain</button>
          <button className="btn-quiet" onClick={log.reload}>Refresh</button>
        </div>
        <Note note={verify.note} />
        <Table rows={log.data} error={log.error} id={(a) => a.id} empty="No entries." columns={[
          { head: "No.", right: true, cell: (a) => a.id },
          { head: "Time", cell: (a) => showTime(a.at) },
          { head: "Who", cell: (a) => a.actor },
          { head: "Action", cell: (a) => a.action },
          { head: "Target", cell: (a) => <Id>{a.target}</Id> },
          { head: "Outcome", cell: (a) => <Status value={a.outcome} /> },
        ]} />
      </Panel>
      <Panel title="Redemption requests"><Table rows={redemptions.data} error={redemptions.error} columns={redemptionColumns} id={(r) => r.request_id} empty="No requests yet." /></Panel>
    </>
  );
}
