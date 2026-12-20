# 8. Metrics and dashboard

> **Reference.** The exporter below was written for route v1 and is reused by route v2 with more data sources. Route v2 observability is summarised in [its own section](#route-v2-observability), and the monitor for every Zenith route in [the last one](#all-ibc-v2-routes-on-zenith).

The CLI at the PoC commit exposes no metrics, so this repo includes its own exporter. It uses only the Python standard library and reads:

- the relayer SQLite database (`~/.ibc-zxrpl/ibc.db`, read-only, table `packets`),
- both chains over JSON-RPC,
- the watcher state files,
- `systemctl is-active` for the units.

It collects every 30 s and serves `/metrics` and `/health` on `127.0.0.1:18090`.

```bash
python3 scripts/ibcv2_exporter.py once | grep -v '^#'   # one collection, no server
```

## Metrics

| Group | Metrics |
| --- | --- |
| Packets | `ibcv2_packets{src,dst,client,status}`, `ibcv2_packets_pending`, `ibcv2_oldest_pending_seconds`, `ibcv2_last_packet_timestamp_seconds` |
| Latency | `ibcv2_last_packet_recv_seconds`, `ibcv2_last_packet_ack_seconds`, `ibcv2_avg_packet_ack_seconds` (last 20) |
| Chains | `ibcv2_chain_up`, `ibcv2_chain_height`, `ibcv2_rpc_latency_seconds` |
| Wallets | `ibcv2_wallet_balance{chain,wallet,address,denom}` |
| Watcher | `ibcv2_watcher_last_block`, `ibcv2_watcher_lag_blocks`, `ibcv2_watcher_state_age_seconds`, `ibcv2_watcher_retry_queue` |
| Canary | `ibcv2_canary_last_success`, `ibcv2_canary_last_leg_seconds{leg}`, `ibcv2_canary_runs_24h{result}`, `ibcv2_canary_success_ratio_24h`, `ibcv2_canary_success_ratio_7d` (see [canary](11-canary.md)) |
| Services | `ibcv2_service_up{service}`, `ibcv2_db_up`, `ibcv2_exporter_last_collect_timestamp_seconds` |

The exporter sends its own User-Agent: the Zenith RPC rejects the default Python one.

## Public endpoint

[`nginx/ibcv2-metrics.conf`](../nginx/ibcv2-metrics.conf) publishes `/metrics` and `/health` over HTTPS, following the same pattern as the Hermes metrics endpoint. Deploy the port 80 block first, get the certificate with `certbot certonly --nginx`, then add the 443 block. The `Access-Control-Allow-Origin` header is needed because the dashboard reads the metrics from the browser.

## Dashboard

[`dashboard/ibcv2-section.html`](../dashboard/ibcv2-section.html) is a self-contained section (Tailwind + plain JS) that parses the Prometheus text and shows service status, routes and packets, wallet health (testnet thresholds: ZTH low < 0.15, critical < 0.05; XRP low < 1.5, critical < 0.5) and deployment details. It refreshes every 30 s and shows "Metrics unavailable" if the endpoint fails.

→ Next: [Findings and troubleshooting](09-findings.md)

## Route v2 observability

Route v2 runs a second instance of the same exporter with more sources: the current CLI's own `/metrics` (signers, attestations, event stream, gas), the attestor quorum view and planned test windows. Public endpoints, all behind nginx with TLS:

| Endpoint | Content |
| --- | --- |
| `https://ibcv2-metrics.cumulo.me/v2/metrics` | Prometheus text: packets, chains, wallets, watcher, canary, services, CLI metrics, attestor state and quorum margin |
| `https://ibcv2-metrics.cumulo.me/v2/canary.json` | Last 48 canary runs, status, incidents of the last 7 days, planned tests ([doc 11](11-canary.md), [doc 16](16-failure-tests.md)) |
| `https://ibcv2-metrics.cumulo.me/v2/attestors.json` | Configured attestors per chain, threshold, active count, margin and state of each attestor. The chain of each attestor comes from the CLI metrics, not from its name ([doc 16](16-failure-tests.md)) |
| `https://attestor-testnet.cumulo.me/metrics` | Standalone attestor: operations and signer latency, including Cosmos KMS ([doc 14](14-standalone-attestor.md)) |

Gauges added for route v2:

| Metric | Meaning |
| --- | --- |
| `ibcv2_attestor_state` | 1 ok, 2 error, 3 absent (dropped by the relayer at startup), 0 unknown |
| `ibcv2_attestors_active`, `ibcv2_quorum_margin` | Answering attestors per chain, and how many more can fail before quorum is lost |
| `ibcv2_attestor_operations_total` | Attestor operations, cumulative across relayer restarts |
| `ibcv2_canary_incidents_7d`, `ibcv2_canary_consecutive_failures` | Incidents exclude planned tests listed in `planned.json` |
| `ibcv2_cli_metrics_up` | Whether the CLI's own metrics endpoint answered |

The route v1 endpoints (`/metrics`, `/canary.json` without `/v2`) stopped when route v1 was retired on 2 Dec 2026.

## All IBC v2 routes on Zenith

A separate indexer, public since 14 Dec 2026, watches every IBC v2 route on Zenith Testnet, not only ours. The routers it watches are listed in the JSON. Until Zenith Testnet moved to a new chain in December 2026 they were the official pilot router and the Cumulo router; since then, only the Cumulo router ([doc 17](17-prototype-summary.md#zenith-testnet-migration-december-2026)). It reads router events and light client views from the public Zenith JSON-RPC every minute. It needs no access to the other chains, so packets pending on the counterparty side towards Zenith are not visible. The page is [cumulo.pro/services/ibc/zenith-routes](https://cumulo.pro/services/ibc/zenith-routes). Full reference, example script and alert rules: [`zenith-monitor/`](../zenith-monitor/README.md).

| Endpoint | Content |
| --- | --- |
| `https://ibcv2-metrics.cumulo.me/zenith/routes.json` | One entry per route: light client, quorum, packets, status and daily counts for the last 30 days, plus a summary |
| `https://ibcv2-metrics.cumulo.me/zenith/metrics` | The same state as Prometheus text, prefix `zenith_ibc_` |

| Status | Meaning |
| --- | --- |
| Active | Packet activity in the last 7 days |
| Idle | No activity in 7 days. Not a fault: the route is not being used |
| Stuck | A packet sent from Zenith without ack or timeout for more than 30 minutes |
| Expired | A packet past its timeout and not yet timed out on Zenith |
| Frozen | The light client is frozen |
| Unknown | The light client could not be read |

Metrics to alert on:

| Metric | Meaning |
| --- | --- |
| `zenith_ibc_up` | 1 while the indexed data is fresh |
| `zenith_ibc_route_status` | 0 unknown, 1 active, 2 idle, 3 expired, 4 stuck, 5 frozen |
| `zenith_ibc_route_oldest_pending_seconds` | Age of the oldest packet sent from Zenith without ack or timeout |
| `zenith_ibc_route_expired_unrefunded` | Pending packets past their timeout and not yet timed out on Zenith |
