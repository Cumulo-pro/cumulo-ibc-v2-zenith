# 2. JSON reference

> **Current.** Applies to version 0.1.

`GET https://ibcv2-metrics.cumulo.me/zenith/routes.json`

- No key. Responses are cached for 30 seconds.
- All times are Unix seconds. Days are in UTC.
- Browser requests (CORS) are only allowed from cumulo.pro.

Check `stale` and `generated_at` before using the rest.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `generated_at` | integer | When this document was generated |
| `version` | string | Indexer version |
| `stale` | boolean | `true` when the data may be out of date |
| `chain` | object | State of Zenith Testnet |
| `routers` | array | Watched routers: `label`, `address`, `is_cumulo` |
| `summary` | object | Totals without superseded clients |
| `routes` | array | One entry per client: the Cumulo route first, then by severity and activity |

## `chain`

| Field | Type | Meaning |
|---|---|---|
| `id`, `name` | integer, string | Chain id and name |
| `head` | integer | Latest block of the chain |
| `indexed_block` | integer | Latest block read by the indexer |
| `rpc_up` | boolean | The RPC answered on the last attempt |
| `last_scan_ts` | integer | Last successful scan |
| `reset_detected_ts` | integer or null | Last detected chain reset |

## `summary`

| Field | Meaning |
|---|---|
| `routes` | Current routes |
| `superseded` | Clients replaced by a newer one |
| `active_7d` | Routes with packet activity in the last 7 days |
| `frozen`, `stuck`, `expired` | Routes in each of those states |
| `pending_out` | Packets sent from Zenith without ack or timeout |
| `single_attestor_routes`, `multi_attestor_routes` | Attestation routes with one attestor, and with more than one. Besu routes are in neither |

## `routes[]`

| Field | Type | Meaning |
|---|---|---|
| `router`, `router_address` | string | Router label and address |
| `client_id` | string | Client id on Zenith |
| `status` | string | See [methodology](01-methodology.md#status) |
| `is_cumulo` | boolean | Route on the Cumulo router |
| `counterparty.chain_id` | integer | Chain id of the other chain |
| `counterparty.name` | string | Its name |
| `counterparty.client_id` | string | Client id on the other chain |
| `light_client.address` | string | Light client contract on Zenith |
| `light_client.type` | string | `attestation`, `besu` or `unknown` |
| `light_client.migrations` | integer | Client migrations seen |
| `quorum.attestors` | array | Attestor addresses. Empty for Besu clients |
| `quorum.threshold` | integer or null | Signatures required |
| `quorum.label` | string | `1-of-1`, `2-of-3`, `validators 2/3` |
| `client.latest_height` | integer | Latest height of the other chain known to the client |
| `client.consensus_ts` | integer or null | Time of the other chain at that height |
| `client.age_secs` | integer or null | Age of `consensus_ts` |
| `client.frozen` | boolean | The client is frozen |
| `client.last_update_ts` | integer or null | Last client update on Zenith |
| `client.updates`, `client.misbehaviour` | integer | Updates and misbehaviour events seen |
| `client.checked_ts` | integer | When the light client was last read |
| `client.view_error` | string or null | Error of the last read, if it failed |
| `packets.sent`, `packets.acked`, `packets.timed_out` | integer | Packets that leave Zenith, totals |
| `packets.received` | integer | Packets that arrive at Zenith, total |
| `packets.pending_out` | integer | Sent without ack or timeout |
| `packets.oldest_pending_secs` | integer or null | Age of the oldest pending packet |
| `packets.expired_unrefunded` | integer | Pending packets past their timeout and not yet timed out |
| `last_activity_ts` | integer or null | Last packet event |
| `added_block`, `added_ts` | integer | When the client was added |
| `ports` | array | IBC ports seen on the route |
| `daily` | array | Last 30 days: `day`, `sent`, `received`, `acked`, `timed_out`. Days without events are left out |

## Example

A shortened entry:

```json
{
  "router": "cumulo",
  "client_id": "cli-1449000-936486",
  "status": "active",
  "counterparty": { "chain_id": 1449000, "name": "XRPL EVM Testnet" },
  "light_client": { "type": "attestation", "migrations": 0 },
  "quorum": { "threshold": 2, "label": "2-of-3" },
  "packets": { "sent": 2, "acked": 2, "timed_out": 0, "received": 2, "pending_out": 0 },
  "daily": [{ "day": "2026-12-20", "sent": 2, "received": 2, "acked": 2, "timed_out": 0 }]
}
```
