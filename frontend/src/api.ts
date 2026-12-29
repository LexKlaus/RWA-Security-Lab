/**
 * The only module that talks to the API (Module 09).
 *
 * The session token lives in an HttpOnly cookie that this code cannot read. The CSRF token is kept in memory and
 * never written to localStorage or sessionStorage, so nothing useful is left behind for a later script.
 */
export type Role =
  | "investor" | "firm_admin" | "issuer_operator" | "compliance_officer" | "custodian_operator" | "auditor";

export interface Session {
  username: string; role: Role; org_id: string; org_name: string; investor_id: string | null;
  mfa_active: boolean; csrf_token: string;
}
export interface Investor {
  investor_id: string; org_id: string; legal_name: string | null; country_code: number; investor_type: string;
}
export interface Holding {
  investor_id: string; units: string; pending_redemption_units: string; available_units: string; wallets: string[];
}
export interface KycCase {
  case_id: string; investor_id: string; document_type: string; document_number_masked: string; status: string;
  submitted_at: string;
}
export interface KycReveal { case_id: string; legal_name: string; date_of_birth: string; document_number: string }
export interface Redemption {
  request_id: string; investor_id: string; units: string; status: string; requested_at: string;
}
export interface Asset {
  code: string; name: string; maturity: string; coupon_bps: number; eligible: boolean; haircut_bps: number;
}
export interface AssetChange {
  change_id: string; asset_code: string; eligible: boolean; haircut_bps: number; reason: string; status: string;
  proposed_by: string; proposed_at: string;
}
export interface Position { position_code: string; asset_code: string; account_code: string; quantity: string }
export interface AuditEntry {
  id: number; at: string; actor: string; actor_role: string; action: string; target: string; outcome: string;
  request_id: string;
}
export interface AuditCheck { intact: boolean; entries: number; first_broken_id: number | null }

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message);
  }
}

const BASE = "/api/v1";
let csrfToken = "";

export async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRF-Token"] = csrfToken;
  }
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method, headers, credentials: "same-origin", cache: "no-store", redirect: "error",
      body: method === "POST" ? JSON.stringify(body ?? {}) : undefined,
    });
  } catch {
    throw new ApiError(0, "network", "The lab API cannot be reached. Is the stack running?");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data?.error ?? "unknown", describe(data, response));
  }
  return data as T;
}

function describe(data: { message?: string; fields?: string[] } | null, response: Response): string {
  if (response.status === 429) {
    return `Too many requests. Try again in ${response.headers.get("retry-after") ?? "a few"} seconds.`;
  }
  const fields = (data?.fields ?? []).map((f) => f.replace(/^body\./, "").replaceAll("_", " "));
  if (fields.length > 0) return `Check these fields: ${fields.join(", ")}.`;
  return data?.message ?? "The request failed.";
}

async function startSession(path: string, body: unknown): Promise<Session> {
  const s = await call<Session>("POST", path, body);
  csrfToken = s.csrf_token;
  return s;
}

export const login = (username: string, password: string) => startSession("/auth/login", { username, password });
export const confirmCode = (code: string) => startSession("/auth/mfa", { code });
export async function resume(): Promise<Session> {
  const s = await call<Session>("GET", "/auth/session");
  csrfToken = s.csrf_token;
  return s;
}
export async function logout(): Promise<void> {
  await call("POST", "/auth/logout");
  csrfToken = "";
}
