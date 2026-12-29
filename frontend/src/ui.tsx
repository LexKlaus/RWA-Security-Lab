import { createContext, useCallback, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, call } from "./api";

/** Runs an action; when the API asks for a one-time code, shows the dialog and then repeats the action once. */
export type Guard = <T>(action: () => Promise<T>) => Promise<T>;
export const GuardContext = createContext<Guard>((action) => action());

export function useLoad<T>(path: string): { data: T | null; error: string; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let current = true;
    call<T>("GET", path).then(
      (d) => { if (current) { setData(d); setError(""); } },
      (e: Error) => { if (current) setError(e.message); },
    );
    return () => { current = false; };
  }, [path, turn]);
  return { data, error, reload: useCallback(() => setTurn((t) => t + 1), []) };
}

/** Busy flag, result text and error text for one form or button group. */
export function useAction() {
  const guard = useContext(GuardContext);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const run = async (action: () => Promise<string>) => {
    setBusy(true);
    setNote(null);
    try {
      setNote({ ok: true, text: await guard(action) });
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "cancelled")) setNote({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };
  return { busy, note, run };
}

export function Note({ note }: { note: { ok: boolean; text: string } | null }) {
  if (!note) return null;
  return (
    <p role={note.ok ? "status" : "alert"} className={`mt-3 text-sm ${note.ok ? "text-teal-800" : "text-red-700"}`}>
      {note.text}
    </p>
  );
}

export function Panel({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-line bg-white p-5">
      <h2 className="font-semibold">{title}</h2>
      {hint && <p className="mt-1 max-w-prose text-sm text-muted">{hint}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

const TONE: Record<string, string> = {
  approved: "bg-teal-50 text-teal-900", success: "bg-teal-50 text-teal-900", provider_passed: "bg-sky-50 text-sky-900",
  rejected: "bg-red-50 text-red-900", denied: "bg-red-50 text-red-900", provider_failed: "bg-red-50 text-red-900",
  pending: "bg-amber-50 text-amber-900", proposed: "bg-amber-50 text-amber-900", submitted: "bg-amber-50 text-amber-900",
};
export function Status({ value }: { value: string }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONE[value] ?? "bg-stone-100"}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export interface Column<T> { head: string; cell: (row: T) => ReactNode; right?: boolean }
export function Table<T>({ rows, error, columns, id, empty }: {
  rows: T[] | null; error?: string; columns: Column<T>[]; id: (row: T) => string | number; empty: string;
}) {
  if (error) return <p role="alert" className="text-sm text-red-700">{error}</p>;
  if (!rows) return <p className="text-sm text-muted">Loading</p>;
  if (rows.length === 0) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line text-muted">
            {columns.map((c) => (
              <th key={c.head} scope="col" className={`py-2 pr-4 font-medium ${c.right ? "text-right" : ""}`}>{c.head}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={id(r)} className="border-b border-line last:border-0">
              {columns.map((c) => (
                <td key={c.head} className={`py-2 pr-4 align-top ${c.right ? "text-right tabular-nums" : ""}`}>{c.cell(r)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const Id = ({ children }: { children: string }) => <code className="text-xs whitespace-nowrap">{children}</code>;

export function CodeDialog({ onSubmit, onCancel }: { onSubmit: (code: string) => Promise<void>; onCancel: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit(code);
    } catch (x) {
      setError((x as Error).message);
      setCode("");
      setBusy(false);
    }
  };
  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-black/40 p-4">
      <form role="dialog" aria-modal="true" aria-labelledby="code-title" onSubmit={submit}
        onKeyDown={(e) => { if (e.key === "Escape") onCancel(); }}
        className="w-full max-w-sm rounded-lg bg-white p-6">
        <h2 id="code-title" className="font-semibold">Confirm with a one-time code</h2>
        <p className="mt-1 text-sm text-muted">
          This action needs a second factor. The authenticator is simulated: run the demo-accounts tool to see the code.
        </p>
        <label className="label mt-4">
          6-digit code
          <input className="field tracking-widest" value={code} onChange={(e) => setCode(e.target.value)} autoFocus
            inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required />
        </label>
        <Note note={error ? { ok: false, text: error } : null} />
        <div className="mt-5 flex gap-2">
          <button className="btn" disabled={busy}>Confirm code</button>
          <button type="button" className="btn-quiet" onClick={onCancel}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
