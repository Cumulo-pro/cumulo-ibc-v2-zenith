#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Zenith watcher: Zenith has no public websocket, so the relayer cannot discover
# packets sent from Zenith. This polls our ICS26 router on Zenith for new logs and,
# for every transaction not sent by our relayer (i.e. a user send), triggers
# `ibc relayer relay --chain-id 936485 --tx-hash <tx>`. Restart-safe: it keeps the
# last processed block and the set of handled transactions.
# usage: 08-zenith-watcher.sh start | stop | status | logs | run
# Once the systemd units are installed (docs/07), systemd runs `run`; do not use start/stop.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

POLL="${POLL:-10}"          # seconds between polls
CONF="${CONF:-2}"           # blocks behind head (finalityOffset is 1)
MAX_RANGE=500               # blocks per eth_getLogs call
MAX_TRIES=5                 # relay attempts per tx before giving up
STATE="$LOG_DIR/zenith-watcher.block"
SEEN="$LOG_DIR/zenith-watcher.seen"
RETRY="$LOG_DIR/zenith-watcher.retry"
PIDFILE="$LOG_DIR/zenith-watcher.pid"
LOGFILE="$LOG_DIR/zenith-watcher.log"
running() { [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }
ts() { date -u +%FT%TZ; }

jrpc() {  # jrpc <method> <params-json> -> raw JSON result
  curl -s -m 30 -X POST -H 'content-type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":$2}" "$ZENITH_RPC" | jq -c '.result'
}

relay_tx() {  # relay_tx <tx> -> 0 if the relayer selected a packet
  local tx="$1" out
  out=$(ibc relayer relay --chain-id "$B" --tx-hash "$tx")
  if echo "$out" | grep -q 'PACKET_SELECTION_SELECTED'; then
    echo "$(ts) relayed $tx" ; echo "$tx" >> "$SEEN"; return 0
  fi
  echo "$(ts) relay not selected for $tx: $(echo "$out" | tr '\n' ' ' | head -c 300)"
  return 1
}

loop() {
  ROUTER=$(ibc deploy show "$B" | jq -r '.core.router')
  RELAYER_ADDR=$(addr relayer | tr 'A-F' 'a-f')
  [[ "$ROUTER" == 0x* ]] || die "router address not found for chain $B"
  touch "$SEEN" "$RETRY"
  if [[ ! -s "$STATE" ]]; then
    head=$(( $(jrpc eth_blockNumber '[]' | tr -d '"') ))
    echo $(( head - 50 )) > "$STATE"
  fi
  echo "$(ts) watcher start: router=$ROUTER relayer=$RELAYER_ADDR from_block=$(cat "$STATE") poll=${POLL}s conf=$CONF"

  while true; do
    # 1. retry earlier failures
    if [[ -s "$RETRY" ]]; then
      : > "$RETRY.new"
      while read -r tx tries; do
        grep -qx "$tx" "$SEEN" && continue
        if ! relay_tx "$tx"; then
          (( tries + 1 < MAX_TRIES )) && echo "$tx $((tries + 1))" >> "$RETRY.new" \
            || echo "$(ts) GIVING UP on $tx after $MAX_TRIES attempts (packet may time out and refund)"
        fi
      done < "$RETRY"
      mv "$RETRY.new" "$RETRY"
    fi

    # 2. scan new blocks
    hex=$(jrpc eth_blockNumber '[]' | tr -d '"')
    if [[ "$hex" != 0x* ]]; then echo "$(ts) rpc error reading head"; sleep "$POLL"; continue; fi
    safe=$(( hex - CONF )); last=$(cat "$STATE")
    if (( safe > last )); then
      from=$(( last + 1 )); to=$(( safe < last + MAX_RANGE ? safe : last + MAX_RANGE ))
      logs=$(jrpc eth_getLogs "[{\"address\":\"$ROUTER\",\"fromBlock\":\"$(printf '0x%x' $from)\",\"toBlock\":\"$(printf '0x%x' $to)\"}]")
      if [[ "$logs" == "null" || -z "$logs" ]]; then echo "$(ts) rpc error on getLogs $from-$to"; sleep "$POLL"; continue; fi
      for tx in $(echo "$logs" | jq -r '.[].transactionHash' | sort -u); do
        grep -qx "$tx" "$SEEN" && continue
        sender=$(jrpc eth_getTransactionByHash "[\"$tx\"]" | jq -r '.from' | tr 'A-F' 'a-f')
        if [[ "$sender" == "$RELAYER_ADDR" ]]; then echo "$tx" >> "$SEEN"; continue; fi   # our own recv/ack
        echo "$(ts) new send on Zenith: $tx (from $sender, block range $from-$to)"
        relay_tx "$tx" || echo "$tx 1" >> "$RETRY"
      done
      echo "$to" > "$STATE"
    fi
    sleep "$POLL"
  done
}

case "${1:-start}" in
  run)    loop ;;
  start)  running && { ok "watcher already running (pid $(cat "$PIDFILE"))"; exit 0; }
          nohup "$0" run >> "$LOGFILE" 2>&1 & echo $! > "$PIDFILE"
          sleep 3; running && { ok "watcher running (pid $(cat "$PIDFILE"))"; tail -n 3 "$LOGFILE"; } || die "watcher exited, see $LOGFILE" ;;
  stop)   running && { kill "$(cat "$PIDFILE")"; rm -f "$PIDFILE"; ok "watcher stopped"; } || ok "watcher not running" ;;
  status) running && ok "watcher running (pid $(cat "$PIDFILE")), last block $(cat "$STATE" 2>/dev/null)" || warn "watcher not running" ;;
  logs)   tail -n 50 -f "$LOGFILE" ;;
  *) die "usage: 08-zenith-watcher.sh start|stop|status|logs|run" ;;
esac
