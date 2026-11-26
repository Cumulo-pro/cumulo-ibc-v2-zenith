#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Start, stop or check the relayer. Dual mode: the 6 attestors (type: local) run
# inside the relayer process. Lab only: production runs attestors standalone.
# usage: 05-relayer.sh start | stop | status | logs
# Once the systemd units are installed (docs/07), manage it with systemctl instead.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

PIDFILE="$LOG_DIR/relayer.pid"; LOGFILE="$LOG_DIR/relayer.log"
running() { [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

case "${1:-start}" in
  start)
    running && { ok "relayer already running (pid $(cat "$PIDFILE"))"; exit 0; }
    say "Starting relayer (listen 127.0.0.1:$RELAYER_PORT)"
    nohup "$IBC_BIN" --home "$IBC_HOME" relayer run > "$LOGFILE" 2>&1 &
    echo $! > "$PIDFILE"
    for i in $(seq 1 30); do
      if grep -q "readiness=" "$LOGFILE" 2>/dev/null; then
        ok "$(grep -o 'ChainsConnected:\[[^]]*\]' "$LOGFILE" | tail -1)"
        grep -o 'Subscribed to send packets.*' "$LOGFILE" | sed 's/^/     /' || true
        exit 0
      fi
      running || die "relayer exited, see $LOGFILE"
      sleep 2
    done
    die "relayer did not report readiness in 60s, see $LOGFILE" ;;
  stop)   running && { kill "$(cat "$PIDFILE")"; rm -f "$PIDFILE"; ok "relayer stopped"; } || ok "relayer not running" ;;
  status) running && ok "relayer running (pid $(cat "$PIDFILE"))" || warn "relayer not running" ;;
  logs)   tail -n 50 -f "$LOGFILE" ;;
  *) die "usage: 05-relayer.sh start|stop|status|logs" ;;
esac
