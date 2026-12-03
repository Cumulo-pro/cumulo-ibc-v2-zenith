# 15. XRPL EVM failover proxy

> **Current.** In service for route v2.

Our XRPL EVM node is stopped for about 16 minutes every 12 hours to take a public snapshot. Before this change both routes were down during that window: relayers, watchers and canaries all read the chain from that node. Doc 13 tells what that cost.

`scripts/xrpl-failover-proxy.py` (standard library, localhost only) sits in front of the node:

- While the node is healthy, every JSON-RPC call goes to it.
- When it stops answering, or trails the best public endpoint by more than `MAX_LAG` blocks (5), calls go to third-party endpoints.
- When the node is back and caught up, traffic returns to it.

## Where the fallbacks come from

The fallbacks come from the Cumulo endpoints API, EVM interface:

```
GET https://endpoints-api.cumulo.com.es/v1/xrplevm-testnet/evm/rank?need=logs&preset=relayer&limit=10
```

The proxy keeps up to three endpoints that:

- are **not** operated by Cumulo (`operatedByCumulo: false`), because ours share the node that is down
- support `eth_getLogs` (`need=logs`), which relayers and watchers depend on
- were measured recently (`checkedAt` within 15 minutes) and are in sync (`lagBlocks` ≤ 5)
- answer `eth_chainId` with the expected chain id (checked once per endpoint)

The list is refreshed every 60 s. If the API is unreachable, the last good list is kept.

## What uses it

| Component | XRPL EVM access |
| --- | --- |
| Relayers v1 and v2 (HTTP RPC), watchers, canaries | through the proxy (`127.0.0.1:18548`) |
| Relayer WebSocket subscriptions | node directly. During the window, route v2 falls back to its clearing pass (`clearInterval: 1m` for XRPL EVM) and route v1 to the watcher |
| Exporters | node directly, so the dashboard keeps showing the node's real state |
| Standalone attestor | our own endpoint only, see below |

Unit: `systemd/ibc-zxrpl-xrpl-proxy.service`. The relayers have a drop-in so that they start after it.

## Trust: attestors

An attestor signs what its RPC tells it. During a failover, the attestors that run inside the relayers read the chain through the proxy, so for those minutes they **sign what a third-party node reports**. On testnet that is accepted and documented. For a production deployment, an attestor's fallbacks should be the operator's own nodes only. This is why the standalone attestor (doc 14) does not use the proxy: during the window it simply does not sign, and the 2-of-3 threshold is met by the other two.

## Test without touching the node

Start a second instance whose primary is a closed port and query it:

```bash
env PRIMARY=http://127.0.0.1:1 LISTEN=127.0.0.1:18549 python3 xrpl-failover-proxy.py &
curl -s -X POST -H 'Content-Type: application/json' \
  --data '{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}' http://127.0.0.1:18549
curl -s http://127.0.0.1:18549/metrics    # primary_up 0, requests on upstream="fallback", errors 0
```

## First real snapshot with the proxy (30 Nov 2026, UTC)

| Time | Event |
| --- | --- |
| 15:38:27 | Node stopped. Proxy: `FAILOVER, primary down` in the same second |
| 15:47 | Route v2 canary, in the middle of the window: **OK** (75 s out, 30 s back). The previous one in this window failed with `SEND_FAILED` |
| 15:54:33 | Snapshot done, node restarting |
| 15:55:08 | Proxy: `primary back`, node at the same height as the fallbacks |

The proxy served 501 requests through the fallbacks and had 0 errors. The outbound leg took longer than usual (75 s against about 25 s) because the relayer's WebSocket subscription was down and the packet was picked up by the one-minute clearing pass.

## Metrics

`/metrics` on the proxy:

- `xrpl_proxy_primary_up`
- `xrpl_proxy_fallbacks`
- `xrpl_proxy_api_up`
- `xrpl_proxy_requests_total{upstream="primary|fallback"}`
- `xrpl_proxy_failovers_total`
- `xrpl_proxy_errors_total`

`/health` returns the same state as JSON, with the current fallback list.
