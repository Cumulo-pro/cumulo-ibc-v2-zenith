# 1. Architecture

> **Historical: route v1 architecture.** The concepts (attestation light clients, packet flow, relaying by direction) still apply. The deployment shown here, with all six attestors on the relayer host, was replaced: see the current architecture in the [README](../README.md#current-architecture) and [doc 14](14-standalone-attestor.md).

## Why attestation light clients

IBC normally verifies the counterparty with a consensus light client. Zenith runs EVM execution inside Canton transactions and has no validator set or global state root of its own, so a consensus light client is not available. IBC v2 provides an **attestation light client** for this case: a packet is accepted only when it carries signatures from at least `threshold` of a fixed set of attestors that watch the counterparty chain.

The trust assumption moves from cryptographic verification to a quorum of operators. That is why the quorum size and the independence of its attestors matter.

## Components

| Component | Where | Role |
| --- | --- | --- |
| ICS26 router (proxy) | Both chains | Routes packets, stores commitments and acknowledgements |
| Attestation light client `link-1449000-936485` | Both chains | Verifies packets from the other chain against 2-of-3 attestor signatures |
| GMP | Both chains | General message passing application (port `gmpport`) |
| IFT token CIT | Both chains | Interchain fungible token: burn on send, mint on receive, refund on timeout |
| IBC CLI relayer | Operator host | Delivers packets and acknowledgements, pays gas on both chains |
| 6 attestors | Operator host (lab) | 3 watch XRPL EVM, 3 watch Zenith; sign packet state on request |
| Route watcher | Operator host | Detects sends on both chains and relays by tx hash those the relayer has not picked up (all Zenith sends) |
| Exporter | Operator host | Prometheus metrics from the relayer database, chains, watcher and systemd |

Light clients are crossed: the client on XRPL EVM tracks Zenith and trusts the attestors that watch Zenith, and the reverse.

## Packet flow

1. **Send:** the user calls the IFT contract on the source chain. Tokens are burned and the router stores a packet commitment.
2. **Attest:** attestors watching the source chain check the commitment and sign it.
3. **Recv:** the relayer submits the packet with the signatures to the destination router. The light client checks the 2-of-3 quorum and the IFT mints the tokens.
4. **Ack:** the acknowledgement travels back the same way and clears the commitment on the source chain.
5. **Timeout:** if no delivery happens before the packet timeout (15 minutes by default), the relayer can submit a timeout and the source IFT refunds the tokens.

## Relaying in each direction

| Direction | Discovery | Why |
| --- | --- | --- |
| XRPL EVM → Zenith | Relayer websocket subscription to send events, watcher as fallback after 30 s | Cumulo's XRPL EVM node exposes a JSON-RPC websocket, which can drop silently |
| Zenith → XRPL EVM | Cumulo watcher polls router logs and calls `ibc relayer relay` | Zenith publishes no public websocket, so auto-relay is disabled on that end |

## Lab versus production

In this lab the 6 attestors run inside the relayer process on one host. The quorum is real on chain, but one host controls all keys. The production guidance of the IBC CLI is to run each attestor as a standalone process with its own signer, to never use a 1-of-1 set, and to use a remote signer such as Cosmos KMS. Moving the attestors to separate hosts is the next planned step and does not require redeploying contracts.

→ Next: [Prerequisites](02-prerequisites.md)
