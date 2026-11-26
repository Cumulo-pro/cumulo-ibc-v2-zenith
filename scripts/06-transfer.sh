#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Outbound leg: mint CIT on XRPL EVM and send it to Zenith over IBC.
# XRPL EVM has a websocket, so the relayer picks the packet up on its own.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

IFT_A=$(ibc deploy show "$A" | jq -r '.tokens[0].address')
IFT_B=$(ibc deploy show "$B" | jq -r '.tokens[0].address')
MINT="${MINT:-100000000000000000000}"   # 100 CIT
SEND="${SEND:-10000000000000000000}"    #  10 CIT

curl -s -m 5 "http://127.0.0.1:$RELAYER_PORT/health" >/dev/null 2>&1 || warn "relayer not answering on $RELAYER_PORT, run 05-relayer.sh start"

if [[ "${SKIP_MINT:-0}" != 1 ]]; then
  say "Minting $(human "$MINT") $IFT_SYMBOL to deployer on XRPL EVM"
  ibc tx ift mint --chain "$A" --ift "$IFT_A" --to deployer --from deployer --amount "$MINT" | tail -2
fi
show_balances

say "Sending $(human "$SEND") $IFT_SYMBOL: XRPL EVM $A -> Zenith $B"
T0=$(date +%s)
TX=$(ibc tx ift send --chain "$A" --ift "$IFT_A" --client-id "$CLIENT_ID" --to deployer --from deployer --amount "$SEND" | jq -r '.txHash')
[[ "$TX" == 0x* ]] || die "send did not return a tx hash"
ok "send tx $TX"

say "Waiting for the packet (auto-relay)"
STATE=$(wait_packet "$A" "$TX"); T1=$(date +%s)
[[ "$STATE" == "PACKET_STATE_SUCCEEDED" ]] && ok "packet SUCCEEDED in $((T1-T0)) s" || warn "packet state: $STATE after $((T1-T0)) s"
ibc relayer packets --chain-id "$A" --tx-hash "$TX" | jq '.packets[0]'
show_balances
echo "$(date -u +%FT%TZ) out $A->$B tx=$TX state=$STATE secs=$((T1-T0))" >> "$LOG_DIR/transfers.log"
