# 6. Transfers

> **Reference.** Applies to both routes.

## Outbound: XRPL EVM → Zenith

```bash
./scripts/06-transfer.sh               # mints 100 CIT, sends 10
SKIP_MINT=1 ./scripts/06-transfer.sh   # send only
```

The relayer picks the packet up over the websocket. The script waits until the packet leaves `PENDING`, prints the packet record and balances, and appends a line to `logs/transfers.log`.

## Return: Zenith → XRPL EVM

```bash
MANUAL_RELAY=0 ./scripts/07-return.sh   # the watcher relays it
./scripts/07-return.sh                  # triggers the relay itself
```

Relay within the packet timeout (15 minutes by default). After that, the relay carries a timeout and the tokens are refunded on Zenith.

## Packet record

Recorded on route v1, before Zenith Testnet changed its chain id to 936486:

```json
{
  "state": "PACKET_STATE_SUCCEEDED",
  "sequenceNumber": "3",
  "sourceClientId": "link-1449000-936485",
  "sendTx":  { "txHash": "0x6bf9…", "chainId": "1449000" },
  "recvTx":  { "txHash": "0xdd35…", "chainId": "936485" },
  "ackTx":   { "txHash": "0xbf66…", "chainId": "1449000" },
  "timeoutTx": null
}
```

Query any packet: `ibc relayer packets --chain-id <source-chain> --tx-hash <send-tx>`.

→ Next: [Running as services](07-services.md)
