#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Register both chains, deploy core, crossed 2-of-3 attestation clients, GMP, IFT,
# and link the two IFT tokens. DRY_RUN=1 prints the plan without sending txs.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

DRY=(); [[ "${DRY_RUN:-0}" == 1 ]] && DRY=(--dry-run)

say "Preflight"
[[ "$(rpc "$XRPL_RPC" eth_chainId)"   == "0x$(printf %x "$A")" ]] || die "XRPL EVM testnet not answering on $XRPL_RPC"
[[ "$(rpc "$ZENITH_RPC" eth_chainId)" == "0x$(printf %x "$B")" ]] || die "Zenith not reachable at $ZENITH_RPC"
for k in deployer relayer; do
  ge "$(balance "$ZENITH_RPC" "$(addr "$k")")" "$MIN_ZTH" || die "$k lacks ZTH, run 02-fund.sh"
  ge "$(balance "$XRPL_RPC"   "$(addr "$k")")" "$MIN_XRP" || die "$k lacks XRP on XRPL EVM testnet"
done
ok "both chains up, deployer and relayer funded"

say "Registering chains"
grep -q "chainId: \"$A\"" "$IBC_HOME/ibc.yml" || ibc config add-chain --chain-id "$A" --rpc "$XRPL_RPC" --ws "$XRPL_WS" --deployer deployer >/dev/null
grep -q "chainId: \"$B\"" "$IBC_HOME/ibc.yml" || ibc config add-chain --chain-id "$B" --rpc "$ZENITH_RPC" --deployer deployer >/dev/null   # no websocket
ok "both chains registered"

for c in "$A" "$B"; do
  say "Core on $c"; ibc deploy core --chain "$c" "${DRY[@]}" --yes | tail -5
done

# Crossed pairing: the client on A tracks B and trusts the attestors watching B.
say "Attestation client on $A tracking $B ($THRESHOLD of ${#ATT_B[@]})"
ibc deploy client --chain "$A" --counterparty-chain "$B" --attestors "$(join "${ATT_B[@]}")" --threshold "$THRESHOLD" "${DRY[@]}" --yes | tail -4
say "Attestation client on $B tracking $A ($THRESHOLD of ${#ATT_A[@]})"
ibc deploy client --chain "$B" --counterparty-chain "$A" --attestors "$(join "${ATT_A[@]}")" --threshold "$THRESHOLD" "${DRY[@]}" --yes | tail -4

for c in "$A" "$B"; do
  say "GMP on $c"; ibc deploy gmp --chain "$c" "${DRY[@]}" --yes | tail -3
done
for c in "$A" "$B"; do
  say "IFT on $c"; ibc deploy ift --name "$IFT_NAME" --symbol "$IFT_SYMBOL" --chain "$c" "${DRY[@]}" --yes | tail -3
done

[[ ${#DRY[@]} -gt 0 ]] && { ok "dry run finished"; exit 0; }

IFT_A=$(ibc deploy show "$A" | jq -r '.tokens[0].address')
IFT_B=$(ibc deploy show "$B" | jq -r '.tokens[0].address')
ok "IFT on $A: $IFT_A"; ok "IFT on $B: $IFT_B"

say "Linking tokens"
ibc deploy ift-bridge --chain-a "$A" --ift-a "$IFT_A" --chain-b "$B" --ift-b "$IFT_B" --yes | tail -4
ok "deployment complete"
