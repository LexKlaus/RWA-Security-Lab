import { formatUnits, parseUnits } from "ethers";

const TOKEN_DECIMALS = 6;

/** Base units (decimal string from the API) to a grouped amount. Never goes through a floating-point number. */
export function showUnits(base: string): string {
  const [whole = "0", fraction = ""] = formatUnits(base, TOKEN_DECIMALS).split(".");
  const rest = fraction.replace(/0+$/, "");
  return whole.replace(/\B(?=(\d{3})+$)/g, ",") + (rest ? `.${rest}` : "");
}

/** What the user typed to base units, or null when it is not a positive amount with at most 6 decimals. */
export function readUnits(input: string): string | null {
  const text = input.replaceAll(",", "").trim();
  if (!/^\d{1,20}(\.\d{1,6})?$/.test(text)) return null;
  const units = parseUnits(text, TOKEN_DECIMALS);
  return units > 0n ? units.toString() : null;
}

export const showTime = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
export const showDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
export const showBps = (bps: number) => `${(bps / 100).toFixed(2)}%`;
