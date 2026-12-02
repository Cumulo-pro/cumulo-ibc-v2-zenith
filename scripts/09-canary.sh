#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Synthetic monitoring: one CIT round trip XRPL EVM -> Zenith -> XRPL EVM.
# Outbound is auto-relayed over websocket; the return is relayed by the Zenith
# watcher (no manual relay), so a success proves the whole route works on its own.
# Appends one JSON line per run to logs/canary.jsonl (read by the exporter).
# Run by systemd (ibc-zxrpl-canary.timer); safe to run by hand.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

AMOUNT="${CANARY_AMOUNT:-1000000000000000000}"   # 1 CIT
OUT="$LOG_DIR/canary.jsonl"
exec 9>"$LOG_DIR/canary.lock"
flock -n 9 || { warn "another canary run is in progress"; exit 0; }

IFT_A=$(ibc deploy show "$A" | jq -r '.tokens[0].address')
IFT_B=$(ibc deploy show "$B" | jq -r '.tokens[0].address')

# Zenith suggests a ~500 Gwei priority fee while its base fee is a few wei, and
# `ibc tx ift send` has no gas options. On Zenith the canary therefore calls
# iftTransfer directly with cast and a 1 Gwei tip (same contract call the CLI makes).
TIP="${CANARY_TIP:-1gwei}"; MAXFEE="${CANARY_MAXFEE:-2gwei}"
CAST="${CAST:-$HOME/.foundry/bin/cast}"

send() {  # send <chain> <ift> -> tx hash
  if [[ "$1" == "$B" ]]; then
    local pk; pk=$(ibc keys show deployer --private | jq -r '.privateKey')
    timeout 120 "$CAST" send "$2" "iftTransfer(string,string,uint256)" "$CLIENT_ID" "$(addr deployer)" "$AMOUNT" \
      --priority-gas-price "$TIP" --gas-price "$MAXFEE" --private-key "$pk" --rpc-url "$ZENITH_RPC" --json 2>/dev/null \
      | jq -r '.transactionHash // empty' || true
  else
    ibc tx ift send --chain "$1" --ift "$2" --client-id "$CLIENT_ID" --to deployer --from deployer --amount "$AMOUNT" | jq -r '.txHash' 2>/dev/null || true
  fi
}
leg() {   # leg <chain> <ift> -> "tx state secs"
  local t0 tx state; t0=$(date +%s); tx=$(send "$1" "$2")
  [[ "$tx" == 0x* ]] || { echo "none SEND_FAILED $(( $(date +%s) - t0 ))"; return; }
  state=$(wait_packet "$1" "$tx")
  echo "$tx $state $(( $(date +%s) - t0 ))"
}

START=$(date +%s)
read -r OTX OSTATE OSECS <<<"$(leg "$A" "$IFT_A")"
if [[ "$OSTATE" == "PACKET_STATE_SUCCEEDED" ]]; then
  read -r RTX RSTATE RSECS <<<"$(leg "$B" "$IFT_B")"
else
  RTX=none; RSTATE=SKIPPED; RSECS=0
fi
OK=false; [[ "$OSTATE" == "PACKET_STATE_SUCCEEDED" && "$RSTATE" == "PACKET_STATE_SUCCEEDED" ]] && OK=true

jq -cn --argjson ts "$START" --argjson ok "$OK" \
  --arg otx "$OTX" --arg ostate "$OSTATE" --argjson osecs "$OSECS" \
  --arg rtx "$RTX" --arg rstate "$RSTATE" --argjson rsecs "$RSECS" \
  '{ts:$ts, ok:$ok, out:{tx:$otx,state:$ostate,secs:$osecs}, ret:{tx:$rtx,state:$rstate,secs:$rsecs}}' >> "$OUT"

# keep the file small: last 30 days
tail -n 720 "$OUT" > "$OUT.tmp" && mv "$OUT.tmp" "$OUT"

if $OK; then ok "canary round trip OK: out ${OSECS}s, return ${RSECS}s"
else warn "canary FAILED: out=$OSTATE (${OSECS}s) return=$RSTATE (${RSECS}s)"; exit 1; fi
