#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Route watcher. Polls our ICS26 router on both chains and makes sure every user
# send gets relayed:
#   Zenith   (936485): no public websocket, so every send is relayed by tx hash.
#   XRPL EVM (1449000): the relayer normally picks sends up over its websocket.
#     If after GRACE_A seconds the relayer still does not know the packet (the
#     subscription can drop silently), the watcher relays it by tx hash.
# Restart-safe: per-chain last scanned block, handled txs and retry queue.
# usage: 08-zenith-watcher.sh start | stop | status | logs | run
# Once the systemd units are installed (docs/07), systemd runs `run`; do not use start/stop.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

POLL="${POLL:-10}"          # seconds between polls
CONF="${CONF:-2}"           # blocks behind head (route v1: finalityOffset 1; route v2: finalityOffset 0, CONF=0)
GRACE_A="${GRACE_A:-30}"    # seconds to let the relayer find an XRPL EVM send itself
MAX_RANGE=500
LOOKBACK="${LOOKBACK:-5}"  # re-read the last N blocks each pass: logs of a fresh block may not be indexed yet
MAX_TRIES=5
PIDFILE="$LOG_DIR/zenith-watcher.pid"
LOGFILE="$LOG_DIR/zenith-watcher.log"
running() { [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }
ts() { date -u +%FT%TZ; }

# per-chain files: Zenith keeps the original names (read by the exporter)
f() {  # f <chain> <kind>
  if [[ "$1" == "$B" ]]; then echo "$LOG_DIR/zenith-watcher.$2"; else echo "$LOG_DIR/watcher-$1.$2"; fi
}
rpc_url() { [[ "$1" == "$B" ]] && echo "$ZENITH_RPC" || echo "$XRPL_RPC"; }

jrpc() {  # jrpc <chain> <method> <params-json> -> raw JSON result, or null on any error
  # Never fails: an unreachable RPC (node stopped for a snapshot) or a non-JSON
  # answer (proxy error page) must not kill the watcher under set -e.
  local out
  out=$(curl -s -m 30 -X POST -H 'content-type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":$3}" "$(rpc_url "$1")" 2>/dev/null) || out=""
  [[ -n "$out" ]] || { echo null; return 0; }
  echo "$out" | jq -c '.result' 2>/dev/null || echo null
}

known() {  # known <chain> <tx>: the relayer already tracks a packet for this send
  local n; n=$(ibc relayer packets --chain-id "$1" --tx-hash "$2" | jq '.packets | length' 2>/dev/null)
  [[ "${n:-0}" -gt 0 ]]
}

relay_tx() {  # relay_tx <chain> <tx>
  local out; out=$(ibc relayer relay --chain-id "$1" --tx-hash "$2")
  if echo "$out" | grep -q 'PACKET_SELECTION_SELECTED'; then
    echo "$(ts) [$1] relayed $2"; echo "$2" >> "$(f "$1" seen)"; return 0
  fi
  echo "$(ts) [$1] relay not selected for $2: $(echo "$out" | tr '\n' ' ' | head -c 300)"; return 1
}

handle() {  # handle <chain> <tx>: decide whether this send needs our relay
  local c="$1" tx="$2"
  if [[ "$c" == "$A" ]] && known "$c" "$tx"; then
    echo "$tx" >> "$(f "$c" seen)"; return 0           # relayer found it over the websocket
  fi
  [[ "$c" == "$A" ]] && echo "$(ts) [$c] send $tx not picked up by the relayer after ${GRACE_A}s, relaying"
  relay_tx "$c" "$tx" || echo "$tx 1" >> "$(f "$c" retry)"
}

scan() {  # scan <chain>
  local c="$1" router="${ROUTER[$1]}" hex safe last from to logs tx sender now
  local state; state=$(f "$c" block)
  hex=$(jrpc "$c" eth_blockNumber '[]' | tr -d '"')
  [[ "$hex" == 0x* ]] || { echo "$(ts) [$c] rpc error reading head"; return 0; }
  [[ -s "$state" ]] || echo $(( hex - 50 )) > "$state"
  safe=$(( hex - CONF )); last=$(cat "$state")
  if (( safe <= last )); then [[ "${DEBUG:-0}" == 1 ]] && echo "$(ts) [$c] skip head=$((hex)) safe=$safe state=$last"; return 0; fi
  from=$(( last + 1 - LOOKBACK )); (( from > 0 )) || from=1
  to=$(( safe < last + MAX_RANGE ? safe : last + MAX_RANGE ))
  logs=$(jrpc "$c" eth_getLogs "[{\"address\":\"$router\",\"fromBlock\":\"$(printf '0x%x' $from)\",\"toBlock\":\"$(printf '0x%x' $to)\"}]")
  if [[ "$logs" == "null" || -z "$logs" ]]; then echo "$(ts) [$c] rpc error on getLogs $from-$to"; return 0; fi
  [[ "${DEBUG:-0}" == 1 ]] && echo "$(ts) [$c] scan $from-$to head=$((hex)) state=$last logs=$(echo "$logs" | jq length) txs=$(echo "$logs" | jq -r '[.[].transactionHash] | unique | map(.[0:10]) | join(",")')"
  now=$(date +%s)
  for tx in $(echo "$logs" | jq -r '.[].transactionHash' | sort -u); do
    grep -qx "$tx" "$(f "$c" seen)" && continue
    grep -q "^$tx " "$(f "$c" pending)" && continue
    grep -q "^$tx " "$(f "$c" retry)" && continue
    sender=$(jrpc "$c" eth_getTransactionByHash "[\"$tx\"]" | jq -r '.from // empty' | tr 'A-F' 'a-f')
    [[ "$sender" == 0x* ]] || { echo "$(ts) [$c] rpc error reading sender of $tx, will retry"; return 0; }
    if [[ "$sender" == "$RELAYER_ADDR" ]]; then echo "$tx" >> "$(f "$c" seen)"; continue; fi
    echo "$(ts) [$c] new send: $tx (from $sender, blocks $from-$to)"
    if [[ "$c" == "$A" ]]; then echo "$tx $now" >> "$(f "$c" pending)"; else handle "$c" "$tx"; fi
  done
  echo "$to" > "$state"
}

due() {  # due <chain>: handle XRPL EVM sends whose grace period is over
  local c="$1" p; p=$(f "$c" pending); [[ -s "$p" ]] || return 0
  local now; now=$(date +%s); : > "$p.new"
  while read -r tx t0; do
    if (( now - t0 >= GRACE_A )); then handle "$c" "$tx"; else echo "$tx $t0" >> "$p.new"; fi
  done < "$p"
  mv "$p.new" "$p"
}

retry() {  # retry <chain>
  local c="$1" r; r=$(f "$c" retry); [[ -s "$r" ]] || return 0
  : > "$r.new"
  while read -r tx tries; do
    grep -qx "$tx" "$(f "$c" seen)" && continue
    if [[ "$c" == "$A" ]] && known "$c" "$tx"; then echo "$tx" >> "$(f "$c" seen)"; continue; fi
    if ! relay_tx "$c" "$tx"; then
      (( tries + 1 < MAX_TRIES )) && echo "$tx $((tries + 1))" >> "$r.new" \
        || echo "$(ts) [$c] GIVING UP on $tx after $MAX_TRIES attempts (packet may time out and refund)"
    fi
  done < "$r"
  mv "$r.new" "$r"
}

loop() {
  declare -gA ROUTER
  ROUTER[$A]=$(ibc deploy show "$A" | jq -r '.core.router')
  ROUTER[$B]=$(ibc deploy show "$B" | jq -r '.core.router')
  RELAYER_ADDR=$(addr "${RELAYER_KEY:-relayer}" | tr 'A-F' 'a-f')
  for c in "$A" "$B"; do
    [[ "${ROUTER[$c]}" == 0x* ]] || die "router address not found for chain $c"
    touch "$(f "$c" seen)" "$(f "$c" retry)" "$(f "$c" pending)"
  done
  echo "$(ts) watcher start: chains=$A,$B router=${ROUTER[$B]} relayer=$RELAYER_ADDR poll=${POLL}s conf=$CONF lookback=$LOOKBACK grace_$A=${GRACE_A}s"
  while true; do
    for c in "$B" "$A"; do retry "$c"; scan "$c"; done
    due "$A"
    sleep "$POLL"
  done
}

case "${1:-start}" in
  run)    loop ;;
  start)  running && { ok "watcher already running (pid $(cat "$PIDFILE"))"; exit 0; }
          nohup "$0" run >> "$LOGFILE" 2>&1 & echo $! > "$PIDFILE"
          sleep 3; running && { ok "watcher running (pid $(cat "$PIDFILE"))"; tail -n 3 "$LOGFILE"; } || die "watcher exited, see $LOGFILE" ;;
  stop)   running && { kill "$(cat "$PIDFILE")"; rm -f "$PIDFILE"; ok "watcher stopped"; } || ok "watcher not running" ;;
  status) running && ok "watcher running (pid $(cat "$PIDFILE"))" || warn "watcher not running" ;;
  logs)   tail -n 50 -f "$LOGFILE" ;;
  *) die "usage: 08-zenith-watcher.sh start|stop|status|logs|run" ;;
esac
