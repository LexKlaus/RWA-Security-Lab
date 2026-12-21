#!/usr/bin/env python3
"""Storage-layout compatibility check for upgradeable contracts (Module 05, CTL-35).

    check_layout.py normalize <forge-storage-layout.json>          # print the committed snapshot form
    check_layout.py compare <old.json> <new.json>                  # exit 1 if the upgrade would corrupt state

Inputs are either raw ``forge inspect <Contract> storageLayout --json`` output or the normalised snapshot form.
Rules (a subset of what OpenZeppelin's upgrades plugin enforces, enough to teach the failure mode):

* every variable of the old layout must still exist at the same slot and offset, with the same name, type and size
  (REMOVED, MOVED, RENAMED, TYPE_CHANGED);
* a new variable may only be appended after the last old slot, or live in its own ERC-7201 namespace
  (INSERTED);
Standard library only, so it runs anywhere Python 3 does (CI, Windows, the backend image).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def normalize(raw: dict) -> list[dict]:
    if "types" not in raw:  # already normalised
        return raw["storage"]
    types = raw.get("types") or {}
    out = []
    for e in raw["storage"]:
        t = types.get(e["type"], {})
        out.append(
            {
                "label": e["label"],
                "slot": str(e["slot"]),
                "offset": int(e["offset"]),
                "type": t.get("label", e["type"]),
                "bytes": str(t.get("numberOfBytes", "?")),
                "namespace": e["type"].split("::")[0] if e["type"].startswith("erc7201(") else "",
            }
        )
    return out


def compare(old: list[dict], new: list[dict]) -> list[str]:
    problems: list[str] = []
    new_by_pos = {(e["slot"], e["offset"]): e for e in new}
    new_by_label = {e["label"]: e for e in new}
    for o in old:
        n = new_by_pos.get((o["slot"], o["offset"]))
        if n is None:
            moved = new_by_label.get(o["label"])
            if moved:
                problems.append(
                    f"MOVED {o['label']}: slot {o['slot']}+{o['offset']} -> {moved['slot']}+{moved['offset']}"
                )
            else:
                problems.append(f"REMOVED {o['label']} (slot {o['slot']}+{o['offset']})")
            continue
        if n["label"] != o["label"]:
            problems.append(f"RENAMED slot {o['slot']}+{o['offset']}: {o['label']} -> {n['label']}")
        if n["type"] != o["type"] or n["bytes"] != o["bytes"]:
            problems.append(f"TYPE_CHANGED {o['label']}: {o['type']} ({o['bytes']}) -> {n['type']} ({n['bytes']})")
    plain_old = [int(o["slot"]) for o in old if not o.get("namespace")]
    last = max(plain_old) if plain_old else -1
    old_pos = {(o["slot"], o["offset"]) for o in old}
    for n in new:
        if (n["slot"], n["offset"]) in old_pos or n.get("namespace"):
            continue
        if int(n["slot"]) <= last:
            problems.append(f"INSERTED {n['label']} at slot {n['slot']}+{n['offset']} inside the existing layout")
    return problems


def _load(path: str) -> list[dict]:
    return normalize(json.loads(Path(path).read_text(encoding="utf-8")))


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "normalize":
        print(json.dumps({"storage": _load(argv[1])}, indent=2))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        problems = compare(_load(argv[1]), _load(argv[2]))
        for p in problems:
            print(p)
        print("compatible" if not problems else f"INCOMPATIBLE: {len(problems)} problem(s)")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
