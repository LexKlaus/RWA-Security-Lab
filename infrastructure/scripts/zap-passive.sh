#!/usr/bin/env bash
# OWASP ZAP PASSIVE scan of the local portal and API (API-ZAP-01). No attack traffic: ZAP only looks at responses to
# (1) its spider on the portal and (2) the normal requests of the Module 09 end-to-end run, sent through ZAP.
# Scope is fixed to the Compose services of this lab; there is no option to scan anything else.
# Prerequisite: the stack is running (docker compose up -d --wait). Exit code 1 on any Medium or High alert.
set -euo pipefail
cd "$(dirname "$0")/../.."
IMAGE="zaproxy/zap-stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c"
NETWORK="rwa-security-lab_lab"
NAME="rwa-lab-zap-$$"
KEY="$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$NAME" --network "$NETWORK" --network-alias zap "$IMAGE" zap.sh -daemon -host 0.0.0.0 \
  -port 8090 -config "api.key=$KEY" -config api.addrs.addr.name='.*' -config api.addrs.addr.regex=true \
  -silent -notel >/dev/null

zap() { docker exec "$NAME" curl -fsS -G "http://127.0.0.1:8090/JSON/$1" --data-urlencode "apikey=$KEY" "${@:2}"; }
for _ in $(seq 60); do zap core/view/version/ >/dev/null 2>&1 && break; sleep 1; done
echo "ZAP $(zap core/view/version/)"

echo "== End-to-end run through ZAP (signed-in API traffic)"
docker compose run --rm -T -e HTTP_PROXY=http://zap:8090 portal-e2e 2>/dev/null | tail -1

echo "== Spider on the portal"
scan=$(zap spider/action/scan/ --data-urlencode "url=http://portal:8080/" | tr -dc '0-9')
until zap spider/view/status/ --data-urlencode "scanId=$scan" | grep -q '"100"'; do sleep 1; done
until zap pscan/view/recordsToScan/ | grep -q '"0"'; do sleep 1; done
echo "messages seen: $(zap core/view/numberOfMessages/ --data-urlencode 'baseurl=http://portal:8080')"

echo "== Alerts"
zap core/view/alerts/ --data-urlencode "baseurl=http://portal:8080" --data-urlencode "count=5000" | python3 -c '
import collections, json, sys
alerts = json.load(sys.stdin)["alerts"]
groups = collections.defaultdict(list)
for a in alerts:
    groups[(a["risk"], a["alert"], a["cweid"])].append(a["url"])
for (risk, name, cwe), urls in sorted(groups.items()):
    print(f"{risk:<14}{name} (CWE-{cwe}), {len(urls)} instance(s), e.g. {urls[0]}")
bad = [k for k in groups if k[0] in ("Medium", "High")]
print("PASS" if not bad else "FAIL", f"API-ZAP-01 {len(bad)} Medium/High alert type(s)")
sys.exit(bool(bad))'
