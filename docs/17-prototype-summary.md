# 17. Prototype summary: what is proven, what production needs

> **Current.** Final state of the prototype, plus the [move to the new Zenith Testnet](#zenith-testnet-migration-december-2026) on 20 Dec 2026. Start here.

Cumulo ran IBC v2 routes between XRPL EVM Testnet (1449000) and Zenith Testnet (then chain 936485) from November to early December 2026. The route used our own contracts, relayer and attestors, and we operated it with production habits: systemd services, public metrics, an hourly synthetic round trip and deliberate failure tests. This page closes the prototype: what it demonstrated, what a production service would need, and the known limitations.

## Final architecture at a glance

- Solidity IBC v2 on both chains: ICS26 router, attestation light clients with a 2-of-3 quorum per direction, GMP and IFT.
- Relayer host: the current IBC CLI relayer with four in-process attestors, the Zenith watcher, the hourly canary, the exporter, a Zenith fee proxy and an XRPL EVM failover proxy.
- Attestor host at a second provider: one standalone attestor per chain behind TLS, reachable only from the relayer host.
- Signer host at a third provider: Cosmos KMS holding the key of the standalone XRPL EVM attestor.

The 2-of-3 quorum gives fault tolerance: any one attestor can fail. It gives distributed trust only when the attestors are run by independent operators, which a single-operator prototype cannot show.

## What is proven

**The route works without manual steps.** The relayer handles both directions, and a watcher rescues the Zenith leg when needed. An hourly canary sends one CIT XRPL EVM → Zenith → XRPL EVM and publishes the result (doc 11).

| Measure | Result | Doc |
| --- | --- | --- |
| Leg time, first CLI version (pilot settings) | 53 to 85 s per leg | 10 |
| Leg time, current CLI with `finalityOffset: 0` | 19 to 33 s per leg | 12 |
| Official Zenith pilot, single attestor, for reference | 88 s and 71 s | 10 |
| Signature with a local key | 0.06 to 0.17 ms | 12, 14 |
| Signature with Cosmos KMS on another continent | 183 to 237 ms | 12, 14 |

**Attestation is 2-of-3 in each direction.** One attestor per chain runs as a standalone service on a second provider, behind TLS and an IP allowlist. The XRPL EVM one signs through Cosmos KMS on a signer host at a third provider (docs 12, 14).

**It survives the failures we could throw at it** (doc 16):

- One attestor down, or its KMS down: packets keep flowing with 2 of 3, and the cause shows in logs and metrics.
- Quorum broken: nothing is sent on chain, and no gas is wasted. Packets are delivered on their own once quorum returns.
- Packet timeout: refunded on its own once the source chain has quorum.
- Our XRPL EVM node stopped twice a day for snapshots: covered by a failover proxy that uses third-party endpoints ranked by the Cumulo endpoints API. 501 requests served through fallbacks and 0 errors in the first real window (doc 15).

**It is observable from the outside.** Public metrics, `/canary.json` with incidents and planned tests, `/attestors.json` with the quorum margin per chain, and the dashboard at cumulo.pro (doc 08). One real incident is documented as a post-mortem (doc 13).

## Route v1 retired (2 Dec 2026)

Route v1 ran the CLI pinned by the official Zenith pilot (commit 21e534c). Route v2 ran the current CLI with `finalityOffset: 0` and Cosmos KMS. Both carried the same hourly canary, so their results can be compared directly:

| Canary | Route v1 (pilot CLI) | Route v2 (current CLI) |
| --- | --- | --- |
| Period | 26 Nov to 2 Dec 2026 | from 28 Nov 2026 |
| Round trips | 147 | 101 |
| Successful | 119 (81 %) | 97 (96 %, 97 % without the planned test) |
| Mean leg, XRPL EVM → Zenith | 83 s | 31 s |
| Mean leg, Zenith → XRPL EVM | 79 s | 33 s |

Route v1 failed in several ways: packets unknown to the relayer (doc 13), packets left pending past 200 s, and sends that failed. Fixing an old CLI brought no value, so we stopped its relayer, watcher, canary and exporter on 2 Dec 2026. Its contracts and keys remain on chain. All three route v2 failures happened during XRPL EVM snapshots, before the failover proxy (doc 15).

## Lessons that matter beyond this route

1. **A relayer that starts while a remote attestor is down drops it, silently, until the next restart** (doc 16, 5.3b). Watch for it: our exporter reports such attestors as `absent`.
2. **Without source chain quorum, packets are neither delivered nor refunded.** Nothing is lost (IFT mints the tokens back on timeout), but they are unavailable until the source attestors return (doc 16, 5.4).
3. **The relayer needs a WebSocket to start.** HTTP failover alone does not cover a relayer start while the node is down (doc 16).
4. **Finality settings dominate latency.** `finalityOffset: 0` cut mean leg times by about 60 % (83 s to 31 s, 79 s to 33 s). A remote signature adds about a quarter of a second.
5. **Zenith's RPC suggests a priority fee about 500 times what it needs.** A small proxy that answers 1 Gwei keeps costs sane, because the CLI has no gas tip option (doc 12).

## What a production service needs

| Area | Prototype | Production |
| --- | --- | --- |
| Attestors | 1 of 3 per chain standalone, 2 inside the relayer process | Every attestor standalone, on separate hosts and providers. Ideally run by independent operators, which is the only way the quorum adds real trust. Each reads its operator's own nodes |
| Signing | KMS for one attestor, local keys for the rest | KMS for every attestor key, with a redundant KMS so one host cannot stop signing |
| Relayer | One instance | Two instances on different hosts. Duplicate relays are harmless (`Noop`) |
| Nodes | Own XRPL EVM node with HTTP failover; public Zenith RPC | Own nodes for both chains, with HTTP and WebSocket failover |
| Monitoring | Canary, quorum view, public dashboard | Same, plus alerting (doc 16 table) and a watchdog that restarts the relayer once a dropped attestor answers |
| Operations | Manual upgrades, snapshot-window rule | Same rules, written runbooks, a tested restore of the relayer database |

## Zenith Testnet migration (December 2026)

On 16 December 2026 Zenith Testnet moved to the official Canton TestNet, as a new chain with a new chain id: 936486 instead of 936485. Contracts and clients on the old chain did not carry over, including those of the official pilot. We redeployed the Zenith side of route v2 on 20 December 2026 and created a new client pair. The contracts on XRPL EVM Testnet are the same as before.

| Item | Current value |
| --- | --- |
| Zenith Testnet chain id | 936486 |
| Client id, both chains | `cli-1449000-936486` |
| ICS26 router, Zenith Testnet | `0x538c3b21e406bC9FeADdf4a4F88DEa51f72d6188` |
| CIT token, Zenith Testnet | `0x021FB7558389b1225EDB55306CDfaDa56C8483A1` |
| ICS26 router, XRPL EVM Testnet | `0x2DB42e8d5113f37528E75631619914ec94B8976c` (unchanged) |
| CIT token, XRPL EVM Testnet | `0xa27A98FD7716E608857F75E899C9bb3B21fc26D7` (unchanged) |
| Explorer | [explorer.zenith.network](https://explorer.zenith.network) |

- The new Zenith router has the same address as the retired route v1 router ([doc 10](10-results.md)). They are different deployments on different chains.
- The quorum is still 2-of-3. The attestors that watch Zenith kept their names, `attestor-936485-1/2/3`.
- The gap shows as an incident in the public canary.
- The exporter took the chain of a remote attestor from its name, so it listed one of them under the old chain. It now uses the chain the CLI reports.
- Results and failure tests in this repository were measured on the old chain.

## If Zenith Testnet resets

This happened once, in December 2026 (see above). A testnet reset wipes our contracts and the IBC clients on Zenith. The XRPL EVM side survives, but its client points to a chain that no longer exists. To bring the route back:

1. Stop the relayer, watcher and canary timer, and add a planned window to `planned.json` so the gap is not counted as an incident.
2. Redeploy the IBC stack and the CIT IFT on Zenith (doc 04), and fund the wallets again (doc 03).
3. Create a new client pair and register the IFT bridges on both sides (docs 04, 12). Update `CLIENT_ID` in the units.
4. Reset the watcher state files (`zenith-watcher.*`) and the exporter state file. Keep the canary history.
5. Start the services and wait for a green canary (docs 07, 11).

## Known limitations

- Two of three attestors per chain share the relayer's host, so in practice one host controls the quorum. This was accepted for the prototype: every key belongs to Cumulo anyway, so moving them would not change who can sign.
- During snapshot failover, in-process attestors read XRPL EVM through third-party endpoints.
- No relayer restarts inside the snapshot window (:38 to :54 at 03 and 15 UTC).
- All traffic is our own canary. The route has no third-party users.
