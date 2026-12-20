# 5. Relayer and Zenith watcher

> **Reference.** The Zenith watcher described here serves both routes and still relays the Zenith → XRPL EVM direction of route v2. Relayer settings specific to route v2 are in [doc 12](12-route-v2-current-cli-kms.md).

## Relayer

```bash
./scripts/05-relayer.sh start
```

Expected (recorded on route v1, before Zenith Testnet changed its chain id to 936486):

```
  ok ChainsConnected:[1449000 936485]
     Subscribed to send packets ... chainID=1449000 clientIDs=[link-1449000-936485]
```

Only XRPL EVM is subscribed: Zenith has no websocket. In route v1 the 6 attestors ran inside this process (`type: local`). In route v2, four still do and one per chain runs standalone ([doc 14](14-standalone-attestor.md)). When the relayer runs on the same host as the XRPL EVM node, point it at the node's local websocket (`ws://127.0.0.1:8543`) instead of the public endpoint.

## Route watcher

Without a websocket the relayer cannot discover packets sent from Zenith. The CLI can still relay a known transaction with `ibc relayer relay --chain-id <chain> --tx-hash <tx>`; the watcher automates that. It also covers XRPL EVM as a safety net: on 26 November 2026 the relayer's websocket subscription dropped silently after several idle hours and an outbound send was only delivered after a manual relay (see [findings](09-findings.md)).

```bash
./scripts/08-zenith-watcher.sh start
./scripts/08-zenith-watcher.sh logs
```

How it works:

- Every 10 s it reads the logs of our ICS26 router on both chains, 2 blocks behind head.
- Transactions sent by our relayer (recv and ack) are skipped. Any other transaction touching the router is a user send.
- Zenith sends are relayed right away with `ibc relayer relay`.
- XRPL EVM sends get a grace period (`GRACE_A`, 30 s) for the relayer to pick them up over its websocket. If the relayer still does not know the packet, the watcher relays it.
- Failed relays are retried up to 5 times; after that the log warns that the packet may time out and refund.
- It stores the last scanned block and the handled transactions, so restarts neither skip nor repeat work.

Typical log:

```
watcher start: router=0x538c… relayer=0xd448… from_block=357990 poll=10s conf=2
new send on Zenith: 0xcf2e… (from 0x559a…, block range 358050-358052)
relayed 0xcf2e…
```

Settings (environment): `POLL` (default 10 s), `CONF` (default 2 blocks), `GRACE_A` (default 30 s). Log lines are prefixed with the chain id.

→ Next: [Transfers](06-transfers.md)
