"""CLI: python -m tmtool {validate|render|check}

validate  run consistency rules; exit 1 on any error
render    validate, then (re)write all generated documents
check     validate, then exit 1 if any generated document differs from what is committed (drift)
"""

from __future__ import annotations

import sys

from tmtool import REPO_ROOT
from tmtool.model import load_model
from tmtool.render import outputs
from tmtool.validate import validate, warnings


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "validate"
    m = load_model()
    errors = validate(m)
    for rule, msg in errors:
        print(f"ERROR {rule}: {msg}")
    for rule, msg in warnings(m):
        print(f"WARN  {rule}: {msg}")
    if errors:
        print(f"Validation failed: {len(errors)} error(s).")
        return 1
    print(
        f"Model valid: {len(m['threats'])} threats, {len(m['controls'])} controls, "
        f"{len(m['requirements'])} requirements, {len(m['trust_boundaries'])} trust boundaries."
    )
    if cmd == "render":
        for path, content in outputs(m).items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO_ROOT)}")
    elif cmd == "check":
        stale = [p for p, c in outputs(m).items() if not p.exists() or p.read_text(encoding="utf-8") != c]
        for p in stale:
            print(f"DRIFT {p.relative_to(REPO_ROOT)} is out of date; run `make threat-model`")
        if stale:
            return 1
        print("Generated documents are up to date.")
    elif cmd != "validate":
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
