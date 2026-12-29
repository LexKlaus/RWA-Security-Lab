import { describe, expect, it } from "vitest";
import { readUnits, showBps, showUnits } from "../src/format";

describe("amounts (API-UI-01)", () => {
  it("shows base units exactly, also above 2^53", () => {
    expect(showUnits("250000000000")).toBe("250,000");
    expect(showUnits("1")).toBe("0.000001");
    expect(showUnits("9007199254740993000001")).toBe("9,007,199,254,740,993.000001");
    expect(showUnits("0")).toBe("0");
  });
  it("reads only positive plain amounts with at most 6 decimals", () => {
    expect(readUnits("1,000.5")).toBe("1000500000");
    expect(readUnits(" 2 ")).toBe("2000000");
    for (const bad of ["", "0", "-1", "1e9", "0.0000001", "0x10", "1.", "abc"]) expect(readUnits(bad)).toBeNull();
  });
  it("shows basis points as percent", () => expect(showBps(350)).toBe("3.50%"));
});
