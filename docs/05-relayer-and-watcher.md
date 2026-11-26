# 5. Relayer and Zenith watcher

## Relayer

```bash
./scripts/05-relayer.sh start
```

Expected:

```
  ok ChainsConnected:[1449000 936485]
     Subscribed to send packets ... chainID=1449000 clientIDs=[link-1449000-936485]
```

Only XRPL EVM is subscribed: Zenith has no websocket. The 6 attestors run inside this process (`type: local`).

## Zenith watcher

Without a websocket the relayer cannot discover packets sent from Zenith. The CLI can still relay a known transaction with `ibc relayer relay --chain-id 936485 --tx-hash <tx>`; the watcher automates that.

```bash
./scripts/08-zenith-watcher.sh start
./scripts/08-zenith-watcher.sh logs
```

How it works:

- Every 10 s it reads the logs of our ICS26 router on Zenith, 2 blocks behind head.
- Transactions sent by our relayer (recv and ack of the other direction) are skipped.
- Any other transaction touching the router is a user send: it calls `ibc relayer relay` with its hash.
- Failed relays are retried up to 5 times; after that the log warns that the packet may time out and refund.
- It stores the last scanned block and the handled transactions, so restarts neither skip nor repeat work.

Typical log:

```
watcher start: router=0x538c… relayer=0xd448… from_block=357990 poll=10s conf=2
new send on Zenith: 0xcf2e… (from 0x559a…, block range 358050-358052)
relayed 0xcf2e…
```

Settings (environment): `POLL` (default 10 s), `CONF` (default 2 blocks).

→ Next: [Transfers](06-transfers.md)
