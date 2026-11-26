#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Create deployer, relayer and 6 attestor keys (3 per watched chain). Idempotent.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

[[ -f "$IBC_HOME/ibc.yml" ]] || { say "Creating config in $IBC_HOME"; ibc config new >/dev/null; }

for k in deployer relayer "${ATT_A[@]}" "${ATT_B[@]}"; do
  if ibc keys list | jq -e --arg n "$k" '.[] | select(.name==$n)' >/dev/null 2>&1; then
    ok "$k exists"
  else
    ibc keys new ecdsa "$k" --populate-config >/dev/null
    ok "$k created"
  fi
done

# The CLI server defaults to 0.0.0.0:3000 (public). Keep it local, on our lab port.
sed -i "s|listenAddr: 0.0.0.0:3000|listenAddr: 127.0.0.1:$RELAYER_PORT|" "$IBC_HOME/ibc.yml"
chmod 700 "$IBC_HOME" "$IBC_HOME/keys"
ok "server bound to 127.0.0.1:$RELAYER_PORT, keystore permissions 700"

say "Addresses"
for k in deployer relayer "${ATT_A[@]}" "${ATT_B[@]}"; do
  printf '     %-22s %s\n' "$k" "$(addr "$k")"
done
