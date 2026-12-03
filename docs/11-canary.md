# 11. Synthetic round trips (canary)

> **Current.** The same canary script runs on route v2 (minute 47 of every hour). Route v1 ran it until 2 Dec 2026.

A systemd timer runs one CIT round trip every hour: XRPL EVM → Zenith (auto-relayed over websocket) and back (relayed by the Zenith watcher). Nobody relays by hand, so a success shows that the whole route works on its own: both chains, the relayer, the attestors and the watcher.

```bash
./scripts/09-canary.sh        # one run by hand
```

Each run appends one JSON line to `logs/canary.jsonl` (the last 720 runs are kept, about 30 days):

```json
{"ts":1795713600,"ok":true,"out":{"tx":"0x…","state":"PACKET_STATE_SUCCEEDED","secs":63},"ret":{"tx":"0x…","state":"PACKET_STATE_SUCCEEDED","secs":81}}
```

If the outbound leg fails, the return is skipped. A lock prevents overlapping runs.

## Install

Route v2 (current):

```bash
sudo cp /home/ibcv2/cumulo-zxrpl/systemd/ibc-zxrpl-v2-canary.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ibc-zxrpl-v2-canary.timer
systemctl list-timers ibc-zxrpl-v2-canary.timer --no-pager
```

The route v2 timer fires at minute 47 of every hour. Its service sets the route v2 environment (`IBC_HOME`, `LOG_DIR=logs-v2`, `CLIENT_ID`, the local RPC proxies), so both routes can share the script without sharing state.

Route v1 (historical, retired 2 Dec 2026) used `ibc-zxrpl-canary.{service,timer}`, firing at minute 17 with up to 2 minutes of random delay.

## Metrics

| Metric | Meaning |
| --- | --- |
| `ibcv2_canary_last_success` | 1 if the last round trip succeeded |
| `ibcv2_canary_last_timestamp_seconds` | Start of the last round trip |
| `ibcv2_canary_last_leg_seconds{leg}` | Duration of each leg of the last round trip |
| `ibcv2_canary_runs_24h{result}` | Successful and failed round trips in the last 24 h |
| `ibcv2_canary_success_ratio_24h`, `ibcv2_canary_success_ratio_7d` | Route availability |

## Cost

Measured on 26 November 2026 with the gas settings below: one round trip costs about 0.00086 ZTH on Zenith (relayer 0.00063 for recv and ack, deployer 0.00023 for the send) plus a few thousandths of XRP. Hourly runs use about 0.02 ZTH per day. The CIT balance does not change: every run returns what it sends.

Zenith suggests a priority fee of about 500 Gwei while its base fee is a few wei, and transactions with a 1 Gwei tip are accepted. Without adjustments a single relayer transaction cost up to 0.18 ZTH. Two settings keep it cheap:

- Relayer: `relayer.chainOverrides` with `gasTipCapMultiplier: 0.002` and `gasFeeCapMultiplier: 0.004` for chain 936485 (see [findings](09-findings.md)).
- Canary sends on Zenith: `ibc tx ift send` has no gas options, so the script calls `iftTransfer(clientId, receiver, amount)` with `cast` and a 1 Gwei tip (`CANARY_TIP`, `CANARY_MAXFEE`).

Keep at least 0.05 ZTH on the relayer and top it up from the Zenith faucet every few days.

→ Back to [README](../README.md)
