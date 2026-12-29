import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";

const session = {
  username: "ada.investor", role: "investor", org_id: "ORG-FIRM-A", org_name: "Alpha Example Capital",
  investor_id: "INV-0001", mfa_active: false, csrf_token: "csrf-1",
};
const holding = {
  investor_id: "INV-0001", units: "5000000", pending_redemption_units: "0", available_units: "5000000",
  wallets: ["<img src=x onerror=alert(1)>"],
};
type Call = { method: string; path: string; headers: Record<string, string>; body: unknown };
let calls: Call[];
let signedIn: boolean;
let confirmed: boolean;

function reply(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status });
}

beforeEach(() => {
  calls = [];
  signedIn = true;
  confirmed = false;
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = url.replace("/api/v1", "");
    const c = { method: init.method!, path, headers: init.headers as Record<string, string>, body: init.body && JSON.parse(String(init.body)) };
    calls.push(c);
    if (path === "/auth/session") return signedIn ? reply(200, session) : reply(401, { error: "not_authenticated", message: "Sign in first." });
    if (path === "/auth/login") return reply(401, { error: "login_failed", message: "Wrong user name or password." });
    if (path === "/auth/mfa") { confirmed = true; return reply(200, { ...session, mfa_active: true, csrf_token: "csrf-2" }); }
    if (path.endsWith("/holding")) return reply(200, holding);
    if (path === "/redemptions" && c.method === "POST") {
      return confirmed ? reply(201, { request_id: "RED-1", investor_id: "INV-0001", units: "1000000", status: "pending", requested_at: "2026-12-29T00:00:00Z" })
        : reply(403, { error: "mfa_required", message: "Confirm with a one-time code first." });
    }
    return reply(200, []);
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); sessionStorage.clear(); });

describe("portal (API-UI-03..07)", () => {
  it("API-UI-03 shows the simulation notice before and after sign-in", async () => {
    signedIn = false;
    render(<App />);
    await screen.findByRole("button", { name: "Sign in" });
    expect(screen.getByText(/Tokens give no legal ownership/)).toBeTruthy();
    cleanup();
    signedIn = true;
    render(<App />);
    await screen.findByText("Investor portal");
    expect(screen.getByText(/Tokens give no legal ownership/)).toBeTruthy();
  });

  it("API-UI-04 asks for a code when the API requires it, then repeats the request with the new CSRF token", async () => {
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Units to redeem"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Request redemption" }));
    fireEvent.change(await screen.findByLabelText("6-digit code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm code" }));
    await screen.findByText("Requested 1 units.");
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts.map((c) => [c.path, c.headers["X-CSRF-Token"]])).toEqual([
      ["/redemptions", "csrf-1"], ["/auth/mfa", "csrf-1"], ["/redemptions", "csrf-2"],
    ]);
  });

  it("API-UI-05 cancelling the code dialog sends nothing more", async () => {
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Units to redeem"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Request redemption" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });

  it("API-UI-06 renders data as text, never as markup", async () => {
    render(<App />);
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });

  it("API-UI-07 keeps no token or password in web storage and clears a refused password", async () => {
    signedIn = false;
    render(<App />);
    fireEvent.change(await screen.findByLabelText("User name"), { target: { value: "ada.investor" } });
    const password = screen.getByLabelText("Password") as HTMLInputElement;
    fireEvent.change(password, { target: { value: "wrong-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByText("Wrong user name or password.");
    expect(password.value).toBe("");
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });
});
