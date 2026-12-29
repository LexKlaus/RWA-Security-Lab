#!/usr/bin/env bash
# Runs inside the test-runner container with the repository mounted at /repo.
#   contracts : forge build + forge test (FOUNDRY_PROFILE=ci: 1024 fuzz runs, 256x32 invariants)
#   tools     : Module 01 threat model + drift check, Module 05 role-matrix and storage-layout tests
#   backend   : backend + Modules 02-09 off-chain tests (database tests run against the compose PostgreSQL)
#   crosschain: Phase 4 two-chain end-to-end run (E2E-P4-01..12) on two Anvil nodes started inside the
#               container, then the Echidna property run (ECH-01..07) on a fork of chain A
# Usage: docker compose --profile tests run --rm tests [contracts|tools|backend|crosschain|all]   (default: all)
# The portal unit tests (API-UI-xx) run when the portal image is built (docker compose build portal).
# Repository-hygiene tests (REPO-xx) need git and run in CI and with `uv run pytest` on the host.
set -uo pipefail
cd /repo
what="${1:-all}"
declare -A result

run() {
  local name="$1"; shift
  echo; echo "================ $name ================"
  if "$@"; then result[$name]="PASS"; else result[$name]="FAIL"; fi
}

if [ ! -f contracts/lib/forge-std/src/Test.sol ]; then
  echo "contracts/lib is empty: run 'git submodule update --init --recursive' on the host first" >&2
  exit 2
fi

if [ "$what" = all ] || [ "$what" = contracts ]; then
  run contracts bash -c 'cd contracts && forge build && FOUNDRY_PROFILE=ci forge test'
fi
if [ "$what" = all ] || [ "$what" = tools ]; then
  run tools bash -c '/opt/venv-tools/bin/python -m pytest -p no:cacheprovider 01-threat-modeling/tests 05-access-control/tests/model \
    && cd 01-threat-modeling && /opt/venv-tools/bin/python -m tmtool check'
fi
if [ "$what" = all ] || [ "$what" = backend ]; then
  run backend bash -c 'cd backend && /opt/venv-backend/bin/python -m pytest -p no:cacheprovider'
fi

if [ "$what" = all ] || [ "$what" = crosschain ]; then
  run crosschain bash -c '
    set -e
    anvil --chain-id 31337 --hardfork osaka --port 8545 > /tmp/anvil-a.log 2>&1 & a=$!
    anvil --chain-id 31338 --hardfork osaka --port 8546 > /tmp/anvil-b.log 2>&1 & b=$!
    trap "kill $a $b" EXIT
    for _ in $(seq 50); do cast chain-id --rpc-url http://127.0.0.1:8546 >/dev/null 2>&1 && break; sleep 0.2; done
    export LAB_PYTHON=/opt/venv-backend/bin/python FOUNDRY_OFFLINE=true
    infrastructure/scripts/phase4-e2e.sh
    infrastructure/scripts/echidna-check.sh'
fi

echo; echo "================ summary ================"
status=0
for k in "${!result[@]}"; do
  echo "${result[$k]}  $k"
  [ "${result[$k]}" = PASS ] || status=1
done
exit "$status"
