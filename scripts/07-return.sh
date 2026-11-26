#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Return leg: send CIT from Zenith back to XRPL EVM. Zenith has no websocket, so the
# relay is triggered by tx hash with `ibc relayer relay`. Do it within the packet
# timeout (15 min by default); after that the relay becomes a timeout + refund.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

IFT_A=$(ibc deploy show "$A" | jq -r '.tokens[0].address')
IFT_B=$(ibc deploy show "$B" | jq -r '.tokens[0].address')
SEND="${SEND:-10000000000000000000}"   # 10 CIT

curl -s -m 5 "http://127.0.0.1:$RELAYER_PORT/health" >/dev/null 2>&1 || warn "relayer not answering on $RELAYER_PORT, run 05-relayer.sh start"
show_balances

say "Sending $(human "$SEND") $IFT_SYMBOL: Zenith $B -> XRPL EVM $A"
T0=$(date +%s)
TX=$(ibc tx ift send --chain "$B" --ift "$IFT_B" --client-id "$CLIENT_ID" --to deployer --from deployer --amount "$SEND" | jq -r '.txHash' 2>/dev/null || true)
[[ "$TX" == 0x* ]] || die "return send did not return a tx hash"
ok "send tx $TX"

if [[ "${MANUAL_RELAY:-1}" == 1 ]]; then
  sleep 8
  say "Triggering the relay by tx hash (no websocket on Zenith)"
  ibc relayer relay --chain-id "$B" --tx-hash "$TX" | head -12
else
  say "Leaving the relay to the Zenith watcher (MANUAL_RELAY=0)"
fi
STATE=$(wait_packet "$B" "$TX"); T1=$(date +%s)
[[ "$STATE" == "PACKET_STATE_SUCCEEDED" ]] && ok "return packet SUCCEEDED in $((T1-T0)) s, full round trip" || warn "return packet state: $STATE after $((T1-T0)) s"
ibc relayer packets --chain-id "$B" --tx-hash "$TX" | jq '.packets[0]'
show_balances
echo "$(date -u +%FT%TZ) ret $B->$A tx=$TX state=$STATE secs=$((T1-T0))" >> "$LOG_DIR/transfers.log"
