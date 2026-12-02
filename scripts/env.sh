#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Cumulo lab: IBC v2 route XRPL EVM Testnet <-> Zenith Testnet.
# Adapted from cosmos/ibc-zenith-poc (scripts/env.sh). Sourced, not run.

set -euo pipefail

# --- Chain A: XRPL EVM Testnet (has websocket, auto-relay source) -------------
XRPL_CHAIN_ID=1449000
XRPL_RPC="${XRPL_RPC:-https://json-rpc.xrpl.cumulo.com.es}"
XRPL_WS="${XRPL_WS:-wss://ws.xrpl.cumulo.com.es}"

# --- Chain B: Zenith Testnet (no public websocket) ----------------------------
ZENITH_CHAIN_ID=936485
ZENITH_RPC="${ZENITH_RPC:-https://rpc.testnet.zenith.network}"
ZENITH_EXPLORER="https://explorer.testnet.zenith.network"
ZENITH_API="$ZENITH_EXPLORER/api"

A=$XRPL_CHAIN_ID
B=$ZENITH_CHAIN_ID

# --- Attestors: 3 per watched chain, threshold 2 ------------------------------
# attestor-<chain>-N watches <chain> and signs for the client that tracks <chain>.
THRESHOLD=2
ATT_A=(attestor-$A-1 attestor-$A-2 attestor-$A-3)   # watch XRPL EVM
ATT_B=(attestor-$B-1 attestor-$B-2 attestor-$B-3)   # watch Zenith

# --- IBC CLI ------------------------------------------------------------------
IBC_HOME="${IBC_HOME:-$HOME/.ibc-zxrpl}"          # separate from ~/.ibc and ~/.ibc-zpoc
IBC_BIN="${IBC_BIN:-$HOME/ibc-zenith-poc/bin/ibc}"  # CLI at the PoC commit 21e534c
RELAYER_PORT=3100

# IFT test token
IFT_NAME="${IFT_NAME:-Cumulo Interchain Test}"
IFT_SYMBOL="${IFT_SYMBOL:-CIT}"

# Minimum gas balances before deploying
MIN_ZTH=0.1
MIN_XRP=1

ibc() { "$IBC_BIN" --home "$IBC_HOME" "$@" 2>&1 | grep -v "^WARNING: sonic" || true; }
addr() { ibc keys show "$1" | jq -r '.evmAddress'; }
join() { local IFS=,; echo "$*"; }

rpc() {
  local url="$1" method="$2" params="${3:-[]}"
  curl -s -m 30 -X POST -H 'content-type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$method\",\"params\":$params}" \
    "$url" | jq -r '.result // .error.message'
}
balance() {
  local hex; hex=$(rpc "$1" eth_getBalance "[\"$2\",\"latest\"]")
  python3 -c "print(int('$hex',16)/1e18)"
}
ge() { (( $(python3 -c "print(1 if $1 >= $2 else 0)") )); }

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m  ok\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m  !!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m  xx\033[0m %s\n' "$*" >&2; exit 1; }

[[ -x "$IBC_BIN" ]] || die "ibc CLI not found at $IBC_BIN (build it with ibc-zenith-poc/scripts/build-ibc.sh)"
mkdir -p "$IBC_HOME"

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${LOG_DIR:-$REPO_DIR/logs}"; mkdir -p "$LOG_DIR"
CLIENT_ID="${CLIENT_ID:-link-$A-$B}"   # same id on both ends (chain ids sorted)

bal() { ibc query ift balance --chain "$1" --ift "$2" --address deployer | jq -r '.balance'; }
human() { python3 -c "print(int('${1:-0}')/1e18)"; }
show_balances() {
  printf '     XRPL EVM %s: %s %s\n' "$A" "$(human "$(bal "$A" "$IFT_A")")" "$IFT_SYMBOL"
  printf '     Zenith   %s: %s %s\n' "$B" "$(human "$(bal "$B" "$IFT_B")")" "$IFT_SYMBOL"
}
# wait_packet <chain> <txhash>: poll until the packet leaves PENDING (max ~200 s).
wait_packet() {
  local chain="$1" tx="$2" state=""
  for i in $(seq 1 40); do
    state=$(ibc relayer packets --chain-id "$chain" --tx-hash "$tx" | jq -r '.packets[0].state // "UNKNOWN"')
    [[ "$state" == "PACKET_STATE_PENDING" || "$state" == "UNKNOWN" ]] || { echo "$state"; return 0; }
    sleep 5
  done
  echo "$state"
}
