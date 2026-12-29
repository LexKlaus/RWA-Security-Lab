import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, confirmCode, login, logout, resume, type Role, type Session } from "./api";
import { CodeDialog, GuardContext, Note, type Guard } from "./ui";
import { AuditorView, ComplianceView, CustodianView, FirmView, InvestorView, IssuerView } from "./views";

const VIEWS: Record<Role, { title: string; View: (p: { session: Session }) => React.ReactNode }> = {
  investor: { title: "Investor portal", View: InvestorView },
  firm_admin: { title: "Investor firm", View: FirmView },
  issuer_operator: { title: "Issuer dashboard", View: IssuerView },
  compliance_officer: { title: "Compliance dashboard", View: ComplianceView },
  custodian_operator: { title: "Custodian dashboard", View: CustodianView },
  auditor: { title: "Auditor view", View: AuditorView },
};

/** Shown on every page, signed in or not (CTL-34, BR-16). */
function SimulationNotice() {
  return (
    <p className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-950">
      <strong>Simulation.</strong> All parties, assets and balances are fictional. Tokens give no legal ownership; the
      issuer&apos;s off-chain register is the register of record.
    </p>
  );
}

function SignIn({ onSignedIn }: { onSignedIn: (s: Session) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      onSignedIn(await login(username.trim().toLowerCase(), password));
    } catch (x) {
      setError((x as Error).message);
      setPassword("");
      setBusy(false);
    }
  };
  return (
    <main className="mx-auto w-full max-w-sm px-4 py-16">
      <h1 className="text-2xl font-semibold">RWA Security Lab</h1>
      <p className="mt-2 text-sm text-muted">
        Sign in with a fictional demo account. To list them, run{" "}
        <code className="text-xs">docker compose run --rm demo-accounts</code>
      </p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        <label className="label">User name
          <input className="field" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
        </label>
        <label className="label">Password
          <input className="field" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password" required />
        </label>
        <button className="btn w-full" disabled={busy}>Sign in</button>
      </form>
      <Note note={error ? { ok: false, text: error } : null} />
    </main>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [asking, setAsking] = useState(false);
  const answer = useRef<{ done: () => void; cancel: () => void } | null>(null);

  useEffect(() => { resume().then(setSession, () => setSession(null)); }, []);

  const guard = useCallback<Guard>(async (action) => {
    try {
      return await action();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setSession(null); // expired or revoked: back to sign-in
      if (!(e instanceof ApiError && e.code === "mfa_required")) throw e;
    }
    await new Promise<void>((resolve, reject) => {
      answer.current = { done: resolve, cancel: () => reject(new ApiError(0, "cancelled", "Cancelled.")) };
      setAsking(true);
    });
    return action();
  }, []);

  const current = session ? VIEWS[session.role] : null;
  return (
    <GuardContext.Provider value={guard}>
      <SimulationNotice />
      {session === null && <SignIn onSignedIn={setSession} />}
      {session && current && (
        <>
          <header className="border-b border-line bg-white">
            <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4">
              <div>
                <h1 className="text-lg font-semibold">{current.title}</h1>
                <p className="text-sm text-muted">{session.org_name}, signed in as {session.username}</p>
              </div>
              <button className="btn-quiet" onClick={() => { void logout().finally(() => setSession(null)); }}>Sign out</button>
            </div>
          </header>
          <main className="mx-auto max-w-5xl space-y-5 px-4 py-6"><current.View session={session} /></main>
        </>
      )}
      {asking && (
        <CodeDialog
          onSubmit={async (code) => { setSession(await confirmCode(code)); setAsking(false); answer.current?.done(); }}
          onCancel={() => { setAsking(false); answer.current?.cancel(); }}
        />
      )}
    </GuardContext.Provider>
  );
}
