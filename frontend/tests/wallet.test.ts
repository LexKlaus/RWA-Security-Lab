// @vitest-environment node
// ethers and Node agree on byte arrays only outside jsdom.
import { verifyMessage } from "ethers";
import { describe, expect, it } from "vitest";
import { checkChallenge, temporaryWallet } from "../src/wallet";

const wallet = "0x" + "Ab".repeat(20);
const text = (w = wallet.toLowerCase(), inv = "INV-0001", chain = "31337", nonce = "n1") =>
  `RWA Security Lab (SIMULATION, no legal effect)\nLink wallet ${w} to investor ${inv}.\nChain: ${chain}\nNonce: ${nonce}`;

describe("wallet challenge (API-UI-02)", () => {
  it("accepts exactly the expected text", () => {
    expect(() => checkChallenge(text(), wallet, "INV-0001", "n1")).not.toThrow();
  });
  it.each([
    ["another investor", text(undefined, "INV-0002")],
    ["another wallet", text("0x" + "cd".repeat(20))],
    ["another chain", text(undefined, undefined, "1")],
    ["another nonce", text(undefined, undefined, undefined, "n2")],
    ["added text", text() + "\nI also approve a transfer."],
  ])("refuses to sign %s", (_name, message) => {
    expect(() => checkChallenge(message, wallet, "INV-0001", "n1")).toThrow(/Nothing was signed/);
  });
  it("signs with the address it shows", async () => {
    const w = temporaryWallet();
    expect(verifyMessage("hello", await w.sign("hello"))).toBe(w.address);
  });
});
