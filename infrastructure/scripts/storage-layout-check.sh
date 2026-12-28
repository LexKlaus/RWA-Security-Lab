#!/usr/bin/env bash
# Storage-layout check for the upgradeable ProgrammeConfig (CTL-35), tests UPG-LAYOUT-01..03.
#   UPG-LAYOUT-01  current ProgrammeConfig source == committed snapshot (any change must be a deliberate upgrade)
#   UPG-LAYOUT-02  the correct V2 (append-only) is accepted as an upgrade of the snapshot
#   UPG-LAYOUT-03  the broken V2 (inserted variable) is REJECTED - proves the check can fail
# Usage: infrastructure/scripts/storage-layout-check.sh [--update]   (needs forge and python3)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECK="$ROOT/tools/storage-layout/check_layout.py"
SNAP="$ROOT/contracts/storage-layouts/ProgrammeConfig.json"
TMP="$(mktemp -d)"
trap 'rm -f "$TMP"/*.json; rmdir "$TMP"' EXIT
cd "$ROOT/contracts"

inspect() { forge inspect "$1" storageLayout --json > "$TMP/$2.json"; }
inspect src/governance/ProgrammeConfig.sol:ProgrammeConfig current
inspect test/governance/ProgrammeConfigV2.sol:ProgrammeConfigV2 v2
inspect test/governance/ProgrammeConfigV2.sol:ProgrammeConfigV2BadLayout v2bad

if [ "${1:-}" = "--update" ]; then
  python3 "$CHECK" normalize "$TMP/current.json" > "$SNAP"
  echo "snapshot updated: $SNAP"
  exit 0
fi

fail=0
echo "== UPG-LAYOUT-01 snapshot vs current ProgrammeConfig"
if python3 "$CHECK" compare "$SNAP" "$TMP/current.json" && python3 "$CHECK" compare "$TMP/current.json" "$SNAP"; then
  echo "PASS UPG-LAYOUT-01"; else echo "FAIL UPG-LAYOUT-01 (layout changed: review, then --update)"; fail=1; fi
echo "== UPG-LAYOUT-02 snapshot -> ProgrammeConfigV2 (append-only)"
if python3 "$CHECK" compare "$SNAP" "$TMP/v2.json"; then echo "PASS UPG-LAYOUT-02"; else echo "FAIL UPG-LAYOUT-02"; fail=1; fi
echo "== UPG-LAYOUT-03 snapshot -> ProgrammeConfigV2BadLayout (must be rejected)"
if python3 "$CHECK" compare "$SNAP" "$TMP/v2bad.json"; then echo "FAIL UPG-LAYOUT-03 (bad layout accepted)"; fail=1; else echo "PASS UPG-LAYOUT-03 (rejected as expected)"; fi
exit "$fail"
