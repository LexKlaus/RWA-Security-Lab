#!/bin/bash
# Container healthcheck: asks the local Anvil node for eth_chainId over plain HTTP and checks that it
# matches ANVIL_CHAIN_ID. Uses bash /dev/tcp so the image needs no curl or CA bundle.
set -euo pipefail
expected=$(printf '0x%x' "${ANVIL_CHAIN_ID:-31337}")
body='{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}'
exec 3<>/dev/tcp/127.0.0.1/8545
printf 'POST / HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s' \
  "${#body}" "$body" >&3
timeout 3 cat <&3 | grep -q "\"result\":\"${expected}\""
