#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Show the gas balances of deployer and relayer on both chains.
# Funding is manual:
#   Zenith:   https://explorer.testnet.zenith.network/faucet (GitHub sign-in,
#             1 ZTH per GitHub account every 24 h; the faucet API no longer
#             accepts requests from outside the page). Split it between
#             deployer and relayer with `cast send` if needed (see docs/03).
#   XRPL EVM: XRPL EVM testnet faucet, or a bank send from a funded testnet key.
# Attestors sign off-chain and need no gas.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

say "Balances"
for k in deployer relayer; do
  a=$(addr "$k")
  zth=$(balance "$ZENITH_RPC" "$a"); xrp=$(balance "$XRPL_RPC" "$a")
  printf '     %-9s %s  ZTH=%s  XRP=%s\n' "$k" "$a" "$zth" "$xrp"
  ge "$zth" "$MIN_ZTH" || warn "$k needs at least $MIN_ZTH ZTH on Zenith testnet: $ZENITH_EXPLORER/faucet"
  ge "$xrp" "$MIN_XRP" || warn "$k needs at least $MIN_XRP XRP on XRPL EVM testnet"
done
