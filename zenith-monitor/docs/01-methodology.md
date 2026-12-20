# 1. Methodology

> **Current.** Applies to version 0.1.

## Source

The only source is the public Zenith Testnet JSON-RPC. Every minute the indexer reads:

- the events of the watched ICS26 routers,
- the light client behind each route: latest height, frozen flag, attestors and threshold.

The watched routers are in the `routers` list of [routes.json](02-json-reference.md).

## Chain changes

On 16 December 2026 Zenith Testnet moved to the official Canton TestNet, as a new chain: 936486 instead of 936485. The monitor only covers the new one. Before the move it watched the official pilot router and the Cumulo router. Now it watches the Cumulo router, redeployed on 20 December 2026. Counts and daily values start again on the new chain.

## What counts as a route

One client registered on a watched router is one route. When a newer client to the same chain is registered on the same router, the older one becomes `superseded`. Superseded clients stay in the JSON, but they are left out of the summary totals and of the Prometheus metrics.

## Status

| Status | Rule | What it implies |
|---|---|---|
| `active` | Packet activity in the last 7 days | The route is in use |
| `idle` | No activity in 7 days | Not a fault. It only means that nobody is using it |
| `stuck` | A packet sent from Zenith without ack or timeout for more than 30 minutes | The packet is still waiting to be relayed |
| `expired` | A packet past its timeout and not yet timed out | It can no longer be delivered. Its timeout still has to be relayed to Zenith |
| `frozen` | The light client is frozen | The route cannot process packets until the client is recovered or replaced |
| `unknown` | The light client could not be read | The state is not confirmed. The route may or may not be working |
| `superseded` | Replaced by a newer client | Listed only for reference |

The "Need attention" card on the public page adds up frozen, stuck, expired and unknown.

## Packets

| Count | Direction |
|---|---|
| Sent, acked, timed out, pending | Packets that leave Zenith |
| Received | Packets that arrive at Zenith |

Totals run from the moment each client was added. Sent and received do not have to match: they are two independent directions. Packets pending on the other chain towards Zenith cannot be seen from Zenith, so a problem in that direction may not show here.

## Reading the age of a light client

A light client only advances when a packet is relayed. An idle route therefore has an old client height by design, and the age alone is not a sign of trouble. It matters when the route is also stuck or expired.

## Reading the quorum

| Label | Meaning |
|---|---|
| `1-of-1` | One attestor, one signature required |
| `2-of-3` | Three attestors, two signatures required |
| `validators 2/3` | Besu light client. It checks signatures of the validator set of the other chain, so there are no attestors |

The label describes the on-chain configuration. It does not say who operates each attestor, or whether the attestors are independent from each other.
