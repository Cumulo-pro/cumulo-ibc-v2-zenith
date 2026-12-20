# 3. Prometheus metrics

> **Current.** Applies to version 0.1.

`GET https://ibcv2-metrics.cumulo.me/zenith/metrics`, in Prometheus text format. Responses are cached for 30 seconds. Superseded clients are not included. All metrics are gauges.

## Monitor and chain

| Metric | Meaning |
|---|---|
| `zenith_ibc_up` | 1 while the last scan is within 3 intervals |
| `zenith_ibc_rpc_up` | The Zenith JSON-RPC answered on the last attempt |
| `zenith_ibc_head_block` | Zenith head block |
| `zenith_ibc_indexed_block` | Lowest indexed block across routers |
| `zenith_ibc_lag_blocks` | Head minus indexed block |
| `zenith_ibc_last_scan_timestamp_seconds` | Last successful scan |
| `zenith_ibc_reset_detected_timestamp_seconds` | Last detected chain reset, 0 if none |

## Routes

Every route metric has the labels `router`, `client` and `counterparty`.

| Metric | Meaning |
|---|---|
| `zenith_ibc_route_info` | Always 1. Extra labels: `lc_type`, `quorum`, `cumulo` |
| `zenith_ibc_route_status` | 0 unknown, 1 active, 2 idle, 3 expired, 4 stuck, 5 frozen |
| `zenith_ibc_route_attestors` | Attestors of the light client |
| `zenith_ibc_route_threshold` | Signatures required |
| `zenith_ibc_route_frozen` | 1 if the light client is frozen |
| `zenith_ibc_route_client_latest_height` | Latest height of the other chain trusted by the client |
| `zenith_ibc_route_client_consensus_age_seconds` | Age of the other chain's time at that height |
| `zenith_ibc_route_client_last_update_timestamp_seconds` | Last client update on Zenith |
| `zenith_ibc_route_packets_total` | Packets by `kind`: `sent`, `received`, `acked`, `timed_out` |
| `zenith_ibc_route_pending` | Packets sent from Zenith without ack or timeout |
| `zenith_ibc_route_oldest_pending_seconds` | Age of the oldest pending packet |
| `zenith_ibc_route_expired_unrefunded` | Pending packets past their timeout and not yet timed out |
| `zenith_ibc_route_last_activity_timestamp_seconds` | Last packet event |

## Useful queries

```promql
# routes by status
count_values("status", zenith_ibc_route_status)

# packets sent per route in the last day
delta(zenith_ibc_route_packets_total{kind="sent"}[1d])

# attestation routes with a single attestor
zenith_ibc_route_attestors == 1
```

Do not alert on the client age alone. A light client only advances when a packet is relayed, so idle routes look old by design.

Ready to use files: [`examples/prometheus.yml`](../examples/prometheus.yml) and [`examples/alerts.yml`](../examples/alerts.yml).
