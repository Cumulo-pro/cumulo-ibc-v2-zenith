# Cumulo IBC v2 · XRPL EVM Testnet ↔ Zenith Testnet

An independent IBC v2 route designed, deployed, operated and failure-tested by [Cumulo](https://cumulo.pro) between **XRPL EVM Testnet** (chain 1449000) and **Zenith Testnet** (chain 936485, the EVM layer of the Canton Network).

Both ends run the Solidity IBC v2 stack (ICS26 router, attestation light clients, GMP, IFT). Each light client trusts a **2-of-3 attestor quorum**. Tokens move with IFT: burned on the source chain, minted on the destination, minted back on timeout. The route is relayed in both directions without manual steps, checked every hour with a synthetic round trip (the canary) and monitored in public.

This is an experimental testnet deployment. It is not affiliated with the official Zenith IBC pilot developed by the Cosmos team.

→ Live dashboard: [cumulo.pro/services/ibc/ibcv2](https://cumulo.pro/services/ibc/ibcv2)
→ Metrics: [ibcv2-metrics.cumulo.me/v2/metrics](https://ibcv2-metrics.cumulo.me/v2/metrics)

## Status

**Prototype complete (December 2026).** Route v2 is the current route. Route v1, built with the CLI pinned by the official pilot, was retired on 2 Dec 2026. What the prototype proved, what a production service would need and the known limitations are in **[docs/17-prototype-summary.md](docs/17-prototype-summary.md)**.

## Why this project

Zenith has no consensus light client: its EVM runs inside Canton transactions, so IBC v2 relies on attestation light clients, where a quorum of operators signs what happened on the other chain. That moves the trust from cryptography to operations. We wanted to learn, with a real route, what operating such a route takes: how fast it is, what breaks, how failures show up and what a production service would need.

## What Cumulo implemented

| Area | Work |
| --- | --- |
| IBC deployment | Solidity IBC v2 stack, attestation clients and the CIT token on both chains, with two CLI generations ([docs 04](docs/04-deploy.md), [12](docs/12-route-v2-current-cli-kms.md)) |
| Attestation | 2-of-3 quorum per direction, a standalone attestor on a separate provider behind TLS, remote signing with Cosmos KMS on a third provider ([docs 12](docs/12-route-v2-current-cli-kms.md), [14](docs/14-standalone-attestor.md)) |
| Relaying and recovery | Relayer in both directions, a watcher for the Zenith side (no public WebSocket), a Zenith fee proxy ([docs 05](docs/05-relayer-and-watcher.md), [12](docs/12-route-v2-current-cli-kms.md)) |
| Reliability | XRPL EVM failover proxy across third-party endpoints, deliberate failure tests, a post-mortem ([docs 13](docs/13-incident-2026-11-27.md), [15](docs/15-xrpl-failover-proxy.md), [16](docs/16-failure-tests.md)) |
| Observability | Exporter, public Prometheus metrics, canary history, attestor quorum view, public dashboard ([docs 08](docs/08-metrics.md), [11](docs/11-canary.md)) |

## Current architecture

```mermaid
flowchart LR
  subgraph XRPL["XRPL EVM Testnet (1449000)"]
    RA["ICS26 router · attestation client<br/>(tracks Zenith, 2-of-3) · IFT CIT"]
  end
  subgraph ZEN["Zenith Testnet (936485)"]
    RB["ICS26 router · attestation client<br/>(tracks XRPL EVM, 2-of-3) · IFT CIT"]
  end
  subgraph P1["Relayer host · provider 1"]
    REL["IBC CLI relayer<br/>+ 4 in-process attestors"]
    W[Zenith watcher]
    PX["Zenith fee proxy<br/>XRPL EVM failover proxy"]
    EXP[Exporter · canary]
  end
  subgraph P2["Attestor host · provider 2"]
    ATT["Standalone attestor<br/>1 per chain, TLS"]
  end
  subgraph P3["Signer host · provider 3"]
    KMS[Cosmos KMS]
  end
  REL -- gRPC over TLS --> ATT
  ATT -- gRPC over TLS --> KMS
  REL -- websocket + JSON-RPC --> XRPL
  REL -- JSON-RPC --> ZEN
  W -- polls router logs --> ZEN
  EXP --> PUB[/public metrics, dashboard/]
```

The quorum gives fault tolerance: any one attestor of a chain can fail and packets keep flowing, as long as the relayer has all three registered. A relayer that starts while a remote attestor is down drops it until its next restart ([doc 16](docs/16-failure-tests.md)), a known limitation. It would give distributed trust only with independent operators, which a single-operator prototype cannot show. Details in [docs 14](docs/14-standalone-attestor.md) and [17](docs/17-prototype-summary.md).

## Results

Observed with the hourly canary, one CIT XRPL EVM → Zenith → XRPL EVM. These are operating results over different periods, not a controlled benchmark.

| | Route v1 (pilot CLI, 26 Nov to 2 Dec 2026) | Route v2 (current CLI, `finalityOffset: 0`, Cosmos KMS, from 28 Nov 2026) |
| --- | --- | --- |
| XRPL EVM → Zenith, mean leg | 83 s | 31 s |
| Zenith → XRPL EVM, mean leg | 79 s | 33 s |
| Successful round trips | 119 of 147 (81 %) | 97 of 101 (96 %) |

Route v1 lost round trips to an incident ([doc 13](docs/13-incident-2026-11-27.md)), to packets unknown to the relayer, to packets left pending past 200 s and to failed sends with the old CLI. All route v2 failures happened during XRPL EVM node snapshots, before the failover proxy, plus one planned test. Deployment and relaying costs: [doc 10](docs/10-results.md).

Failure tests on route v2 ([doc 16](docs/16-failure-tests.md)): attestor down, KMS down, quorum broken, timeout and refund, relayer start with an attestor down, RPC node down.

## Limitations

- Two of three attestors per chain run on the relayer host. All keys belong to one operator.
- During XRPL EVM snapshots, in-process attestors read the chain through third-party endpoints.
- Zenith has no public WebSocket, so the Zenith side depends on a polling watcher.
- All traffic is our own canary.

The full list, and what production needs instead, is in [doc 17](docs/17-prototype-summary.md).

## Documentation

Start with **[17. Prototype summary](docs/17-prototype-summary.md)**. Each document opens with its status: current, reference or historical.

**Current: route v2**

- [11. Synthetic round trips (canary)](docs/11-canary.md)
- [14. Standalone attestor on a separate provider](docs/14-standalone-attestor.md)
- [15. XRPL EVM failover proxy](docs/15-xrpl-failover-proxy.md)
- [16. Deliberate failure tests](docs/16-failure-tests.md)
- [17. Prototype summary](docs/17-prototype-summary.md)

**Reference: applies to both routes**

- [2. Prerequisites](docs/02-prerequisites.md)
- [3. Keys and funding](docs/03-keys-and-funding.md)
- [5. Relayer and Zenith watcher](docs/05-relayer-and-watcher.md)
- [6. Transfers](docs/06-transfers.md)
- [8. Metrics and dashboard](docs/08-metrics.md)
- [9. Findings and troubleshooting](docs/09-findings.md)

**Historical: how the routes were built**

- [1. Architecture (route v1)](docs/01-architecture.md)
- [4. Deploy the IBC stack (route v1)](docs/04-deploy.md)
- [7. Running as services (route v1)](docs/07-services.md)
- [10. Results, addresses and costs (route v1)](docs/10-results.md)
- [12. Route v2, initial stage: current CLI, finality offset 0 and Cosmos KMS](docs/12-route-v2-current-cli-kms.md)
- [13. Incident 27 to 28 Nov 2026 (post-mortem)](docs/13-incident-2026-11-27.md)

## Repository layout

| Path | Content |
| --- | --- |
| `scripts/` | Numbered steps (`01` to `09`), shared `env.sh`, exporter, Zenith fee proxy, XRPL EVM failover proxy |
| `systemd/` | Units and drop-ins for both routes and the standalone attestor |
| `nginx/` | Public metrics endpoint and the attestor gRPC endpoint |
| `dashboard/` | Self-contained HTML/JS section that renders the metrics |
| `tools/` | EVM address of a KMS key, router activity scan |
| `examples/` | Planned test windows for the exporter |

## Credits

Route v1 scripts are adapted from [cosmos/ibc-zenith-poc](https://github.com/cosmos/ibc-zenith-poc) and use the IBC CLI at the commit that PoC was verified against. Route v2 uses the current IBC CLI from [lfdt-ibc/ibc](https://github.com/lfdt-ibc/ibc) and [Cosmos KMS](https://github.com/cosmos/kms). All are Apache-2.0.

## License

Apache-2.0
