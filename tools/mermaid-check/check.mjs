// Parses every mermaid block in the given Markdown or .mmd files with mermaid.parse (syntax check, no rendering).
import { JSDOM } from "jsdom";
import fs from "node:fs";
const dom = new JSDOM("<!doctype html><html><body></body></html>");
globalThis.window = dom.window; globalThis.document = dom.window.document;
globalThis.DOMParser = dom.window.DOMParser; globalThis.Element = dom.window.Element;
const mermaid = (await import("mermaid")).default;
mermaid.initialize({ startOnLoad: false });
let ok = 0, bad = 0;
for (const f of process.argv.slice(2)) {
  const txt = fs.readFileSync(f, "utf8");
  const blocks = f.endsWith(".mmd") ? [txt] : [...txt.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m => m[1]);
  for (const [i, b] of blocks.entries()) {
    try { await mermaid.parse(b); ok++; console.log(`OK   ${f} #${i + 1} (${b.split("\n")[0].trim()})`); }
    catch (e) { bad++; console.log(`FAIL ${f} #${i + 1}: ${String(e.message || e).split("\n").slice(0, 3).join(" | ")}`); }
  }
}
console.log(`${ok} diagrams parsed, ${bad} failed`); process.exit(bad ? 1 : 0);
