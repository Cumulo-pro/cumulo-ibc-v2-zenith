# Cumulo IBC v2 · XRPL EVM Testnet ↔ Zenith Testnet

An independent IBC v2 route operated by [Cumulo](https://cumulo.pro) between **XRPL EVM Testnet** (chain 1449000) and **Zenith Testnet** (chain 936485, the EVM layer of the Canton Network).

Both ends run the Solidity IBC v2 stack (ICS26 router, attestation light clients, GMP, IFT). Each light client trusts a **2-of-3 attestor quorum**. Tokens move with IFT (burn on the source chain, mint on the destination). The route is relayed in both directions without manual steps, is checked every hour with a synthetic round trip and exposes Prometheus metrics.

This is an experimental testnet deployment. It is not affiliated with the official Zenith IBC pilot developed by the Cosmos team.

→ Live dashboard: [cumulo.pro/services/ibc/ibcv2](https://cumulo.pro/services/ibc/ibcv2)
→ Metrics: [ibcv2-metrics.cumulo.me/metrics](https://ibcv2-metrics.cumulo.me/metrics)

## Status

The prototype is complete (December 2026). What it proved, what a production service would need and the known limitations are in **[docs/17-prototype-summary.md](docs/17-prototype-summary.md)**. Failure tests: [docs/16-failure-tests.md](docs/16-failure-tests.md).

## Results

Hourly canary, mean leg time and success rate:

| | Route v1 (pilot CLI, retired 2 Dec 2026) | Route v2 (current CLI, `finalityOffset: 0`, Cosmos KMS) |
| --- | --- | --- |
| XRPL EVM → Zenith | 83 s | 31 s |
| Zenith → XRPL EVM | 79 s | 33 s |
| Successful round trips | 119 of 147 (81 %) | 97 of 101 (96 %) |

Full deployment cost: about 0.014 XRP and 0.018 ZTH. Relaying cost: about 0.0003 XRP and 0.00045 ZTH per transaction. Details → [docs/10-results.md](docs/10-results.md)

## Architecture

```mermaid
flowchart LR
  subgraph XRPL["XRPL EVM Testnet (1449000)"]
    RA[ICS26 router] --- LCA["Attestation client<br/>tracks Zenith, 2-of-3"]
    RA --- IA[IFT CIT]
  end
  subgraph ZEN["Zenith Testnet (936485)"]
    RB[ICS26 router] --- LCB["Attestation client<br/>tracks XRPL EVM, 2-of-3"]
    RB --- IB[IFT CIT]
  end
  subgraph OPS["Cumulo operator host"]
    REL[IBC CLI relayer<br/>+ 6 attestors]
    W[Zenith watcher]
    EXP[Exporter :18090]
  end
  REL -- websocket --> XRPL
  REL -- JSON-RPC --> ZEN
  W -- polls router logs --> ZEN
  W -- relay by tx hash --> REL
  EXP --> PROM[/metrics, dashboard/]
```

More → [docs/01-architecture.md](docs/01-architecture.md)

## Documentation

1. [Architecture](docs/01-architecture.md)
2. [Prerequisites](docs/02-prerequisites.md)
3. [Keys and funding](docs/03-keys-and-funding.md)
4. [Deploy the IBC stack](docs/04-deploy.md)
5. [Relayer and Zenith watcher](docs/05-relayer-and-watcher.md)
6. [Transfers](docs/06-transfers.md)
7. [Running as services](docs/07-services.md)
8. [Metrics and dashboard](docs/08-metrics.md)
9. [Findings and troubleshooting](docs/09-findings.md)
10. [Results, addresses and costs](docs/10-results.md)
11. [Synthetic round trips (canary)](docs/11-canary.md)
12. [Route v2: current CLI, finality offset 0 and Cosmos KMS](docs/12-route-v2-current-cli-kms.md)
13. [Incident 27 to 28 Nov 2026 (post-mortem)](docs/13-incident-2026-11-27.md)
14. [Standalone attestor on a third provider](docs/14-standalone-attestor.md)
15. [XRPL EVM failover proxy](docs/15-xrpl-failover-proxy.md)
16. [Deliberate failure tests (phase 5)](docs/16-failure-tests.md)
17. [Prototype summary](docs/17-prototype-summary.md)

## Repository layout

| Path | Content |
| --- | --- |
| `scripts/` | Numbered steps (`01` to `09`), shared `env.sh`, Prometheus exporter |
| `systemd/` | Units for relayer, watcher, exporter and the hourly canary |
| `nginx/` | Public metrics endpoint |
| `dashboard/` | Self-contained HTML/JS section that renders the metrics |
| `tools/` | Helpers: EVM address of a KMS key, router activity scan |

## Credits

The deployment scripts are adapted from [cosmos/ibc-zenith-poc](https://github.com/cosmos/ibc-zenith-poc) and use the [IBC CLI](https://github.com/cosmos/ibc) at the commit that PoC was verified against. Both are Apache-2.0.

## License

Apache-2.0
