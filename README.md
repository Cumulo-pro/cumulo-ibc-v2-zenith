<div align="center">

<img src="assets/banner.png" alt="Cumulo IBC v2: XRPL EVM to Zenith interchain route" width="100%">

![Route](https://img.shields.io/badge/route-v2-FFA500?labelColor=321A0C)
![Quorum](https://img.shields.io/badge/quorum-2%20of%203-606C37?labelColor=321A0C)
![Canary](https://img.shields.io/badge/canary-hourly-606C37?labelColor=321A0C)
![Status](https://img.shields.io/badge/status-prototype%20complete-A86A24?labelColor=321A0C)

**[Live dashboard](https://cumulo.pro/services/ibc/ibcv2)** &nbsp;·&nbsp; **[All Zenith routes](https://cumulo.pro/services/ibc/zenith-routes)** &nbsp;·&nbsp; **[Metrics](https://ibcv2-metrics.cumulo.me/v2/metrics)** &nbsp;·&nbsp; **[Prototype summary](docs/17-prototype-summary.md)** &nbsp;·&nbsp; **[Revision history](#-revision-history)**

</div>

An independent IBC v2 route designed, deployed, operated and failure-tested by Cumulo between **XRPL EVM Testnet** (chain 1449000) and **Zenith Testnet** (chain 936486, the EVM layer of the Canton Network). Both ends run the Solidity IBC v2 stack, each light client trusts a 2-of-3 attestor quorum, and an hourly synthetic round trip (the canary) checks the route end to end in public.

This is an experimental testnet deployment. It is not affiliated with the official Zenith IBC pilot developed by the Cosmos team.

---

## 🕓 Revision history

What changed in each stage of the project, newest first.

| Version | Date | In short |
|---|---|---|
| **2.4** (current) | 20 December 2026 | Route redeployed on the new Zenith Testnet, chain 936486 |
| **2.3** | 14 December 2026 | Public health monitor for every IBC v2 route on Zenith Testnet |
| **2.2** | 2 December 2026 | Failure tests, quorum view, route v1 retired, prototype complete |
| **2.1** | November 2026 | Standalone attestor on a separate provider and XRPL EVM failover proxy |
| **2.0** | 27 November 2026 | Route v2: current CLI, `finalityOffset: 0` and Cosmos KMS |
| **1.0** | 25 November 2026 | Route v1 with the pilot CLI, watcher, services, metrics and canary |

<details open>
<summary><b>Version 2.4 (20 December 2026)</b></summary>

Zenith Testnet moved to the official Canton TestNet on 16 December 2026 and changed its chain id from 936485 to 936486. The route is back on the new chain ([doc 17](docs/17-prototype-summary.md#zenith-testnet-migration-december-2026)).

**➕ Added**
- New ICS26 router and CIT token on Zenith, and a new client pair: `cli-1449000-936486`. The XRPL EVM contracts did not change.

**🔼 Improved**
- Scripts, units and reference documents use the new chain id and the new explorer. Historical documents keep the old values.
- The exporter takes the chain of each attestor from the CLI metrics, not from its name.
- The Zenith routes monitor has its own documentation and examples in [`zenith-monitor/`](zenith-monitor/README.md): rules, JSON and metrics reference, alert rules.

</details>

<details>
<summary><b>Version 2.3 (14 December 2026)</b></summary>

From one route to all of them. The route itself has not changed.

**➕ Added**
- [Zenith routes monitor](https://cumulo.pro/services/ibc/zenith-routes): light client state, attestation quorum, pending packets and recent activity of every IBC v2 route on Zenith Testnet, the official pilot routes and ours.
- Open data behind it: [/zenith/routes.json](https://ibcv2-metrics.cumulo.me/zenith/routes.json) and [/zenith/metrics](https://ibcv2-metrics.cumulo.me/zenith/metrics) ([doc 08](docs/08-metrics.md#all-ibc-v2-routes-on-zenith)).

</details>

<details>
<summary><b>Version 2.2 (2 December 2026)</b></summary>

The prototype is complete. What it proved, what production needs and the known limitations: [doc 17](docs/17-prototype-summary.md).

**➕ Added**
- Deliberate failure tests: attestor down, KMS down, quorum broken, timeout and refund, relayer start with an attestor down ([doc 16](docs/16-failure-tests.md)).
- Attestor quorum view in the exporter (`/v2/attestors.json`) and planned test windows that do not count as incidents.
- Router activity scan for the pilot routes (`tools/router-scan.py`).

**🔼 Improved**
- The XRPL EVM failover proxy opens its port before loading fallbacks.
- Documentation consolidated: every document is labelled current, reference or historical.

**➖ Removed**
- Route v1 retired on 2 December 2026 after 147 canary runs. Its contracts and keys stay on chain.

</details>

<details>
<summary><b>Version 2.1 (November 2026)</b></summary>

- One attestor per chain moved out of the relayer to a separate provider, behind TLS; the XRPL EVM one signs through Cosmos KMS on a third provider ([doc 14](docs/14-standalone-attestor.md)).
- XRPL EVM failover proxy across third-party endpoints ranked by the Cumulo endpoints API, so the route survives our node's snapshots ([doc 15](docs/15-xrpl-failover-proxy.md)).

</details>

<details>
<summary><b>Version 2.0 (27 November 2026)</b></summary>

- Route v2 on the current IBC CLI with its own metrics, `finalityOffset: 0` and remote signing with Cosmos KMS ([doc 12](docs/12-route-v2-current-cli-kms.md)).
- Zenith fee proxy, because the CLI has no gas tip option and Zenith suggests about 500 times the tip it needs.
- Incident on 27 to 28 November and its fixes ([doc 13](docs/13-incident-2026-11-27.md)).

</details>

<details>
<summary><b>Version 1.0 (25 November 2026)</b></summary>

- Route v1 with the CLI pinned by the official pilot: contracts, 2-of-3 attestation clients and the CIT token on both chains ([docs 01 to 10](docs/01-architecture.md)).
- Zenith watcher, systemd services, Prometheus exporter, dashboard and hourly canary ([doc 11](docs/11-canary.md)).

</details>

---

## 📊 Live dashboard

**[cumulo.pro/services/ibc/ibcv2](https://cumulo.pro/services/ibc/ibcv2)** is the public face of the route: everything in this repository, running and measured in real time.

<a href="https://cumulo.pro/services/ibc/ibcv2">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dashboard-dark.png">
  <img src="assets/dashboard-light.png" alt="Cumulo IBC v2 dashboard with service status, prototype results and the route canary" width="100%">
</picture>
</a>

- **Service status:** relayer, Zenith watcher, canary timer, fee proxy and both RPCs.
- **Route canary:** last round trip, 24 h and 7 d availability, leg times, the last 48 runs and incidents, with planned tests shown apart.
- **Attestor quorum:** active attestors per chain against the 2-of-3 threshold.
- **Signing:** Cosmos KMS and local signers, with signature counts and latency.
- **Relayer health, packets and wallets:** event stream, pending packets, completed packets per direction and gas balances.
- **Contracts:** every route v2 address, linked to the explorers. Route v1 stays as a historical record.

The data comes from open endpoints that anyone can query or scrape: [/v2/metrics](https://ibcv2-metrics.cumulo.me/v2/metrics) (Prometheus), [/v2/canary.json](https://ibcv2-metrics.cumulo.me/v2/canary.json) and [/v2/attestors.json](https://ibcv2-metrics.cumulo.me/v2/attestors.json). How they are built: [doc 08](docs/08-metrics.md).

<sub>Dashboard, December 2026.</sub>

### All IBC v2 routes on Zenith

**[cumulo.pro/services/ibc/zenith-routes](https://cumulo.pro/services/ibc/zenith-routes)** looks beyond our own route: it shows the health, not the volume, of every IBC v2 route on Zenith Testnet.

<a href="https://cumulo.pro/services/ibc/zenith-routes">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/zenith-routes-dark.png">
  <img src="assets/zenith-routes-light.png" alt="Zenith Testnet IBC v2 routes: summary cards and one row per route with status, quorum, client height and packets" width="100%">
</picture>
</a>

- **Status per route:** active, idle, stuck, expired, frozen or unknown, with the rules published on the page.
- **Trust model:** attestors and threshold of each light client.
- **Packets:** sent, received, acked, timed out and pending, with daily values for the last 30 days.

Everything is read from the public Zenith JSON-RPC, so packets pending on the other chain towards Zenith are not visible. The data is open: [/zenith/routes.json](https://ibcv2-metrics.cumulo.me/zenith/routes.json) and [/zenith/metrics](https://ibcv2-metrics.cumulo.me/zenith/metrics) (Prometheus). Rules, field reference and examples: [`zenith-monitor/`](zenith-monitor/README.md).

<sub>Zenith routes monitor, 20 December 2026. After the move to the new chain, ours is the only route it lists.</sub>

---

## 🧭 Why this project

Zenith has no consensus light client: its EVM runs inside Canton transactions, so IBC v2 relies on attestation light clients, where a quorum of operators signs what happened on the other chain. That moves the trust from cryptography to operations. We wanted to learn, with a real route, what operating such a route takes: how fast it is, what breaks, how failures show up and what a production service would need.

---

## 🛠️ What Cumulo implemented

| Area | Work |
|---|---|
| IBC deployment | Solidity IBC v2 stack, attestation clients and the CIT token on both chains, with two CLI generations ([docs 04](docs/04-deploy.md), [12](docs/12-route-v2-current-cli-kms.md)) |
| Attestation | 2-of-3 quorum per direction, a standalone attestor on a separate provider behind TLS, remote signing with Cosmos KMS on a third provider ([docs 12](docs/12-route-v2-current-cli-kms.md), [14](docs/14-standalone-attestor.md)) |
| Relaying and recovery | Relayer in both directions, a watcher for the Zenith side (no public WebSocket), a Zenith fee proxy ([docs 05](docs/05-relayer-and-watcher.md), [12](docs/12-route-v2-current-cli-kms.md)) |
| Reliability | XRPL EVM failover proxy across third-party endpoints, deliberate failure tests, a post-mortem ([docs 13](docs/13-incident-2026-11-27.md), [15](docs/15-xrpl-failover-proxy.md), [16](docs/16-failure-tests.md)) |
| Observability | Exporter, public Prometheus metrics, canary history, attestor quorum view, the [public dashboard](https://cumulo.pro/services/ibc/ibcv2) and the [monitor for all Zenith routes](https://cumulo.pro/services/ibc/zenith-routes) ([docs 08](docs/08-metrics.md), [11](docs/11-canary.md)) |

---

## 🌐 Architecture

```mermaid
flowchart LR
  subgraph XRPL["XRPL EVM Testnet (1449000)"]
    RA["ICS26 router · attestation client<br/>(tracks Zenith, 2-of-3) · IFT CIT"]
  end
  subgraph ZEN["Zenith Testnet (936486)"]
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

Tokens move with IFT: burned on the source chain, minted on the destination, minted back on timeout. The quorum gives fault tolerance: any one attestor of a chain can fail and packets keep flowing, as long as the relayer has all three registered. A relayer that starts while a remote attestor is down drops it until its next restart ([doc 16](docs/16-failure-tests.md)), a known limitation. The quorum would give distributed trust only with independent operators, which a single-operator prototype cannot show.

---

## 📈 Results

Observed with the hourly canary, one CIT XRPL EVM → Zenith → XRPL EVM. These are operating results over different periods, not a controlled benchmark. They were measured before Zenith Testnet moved to chain 936486.

| | Route v1 (pilot CLI, 26 Nov to 2 Dec 2026) | Route v2 (current CLI, from 28 Nov 2026) |
|---|---|---|
| XRPL EVM → Zenith, mean leg | 83 s | 31 s |
| Zenith → XRPL EVM, mean leg | 79 s | 33 s |
| Successful round trips | 119 of 147 (81 %) | 97 of 101 (96 %) |

Route v1 lost round trips to an incident ([doc 13](docs/13-incident-2026-11-27.md)), to packets unknown to the relayer, to packets left pending past 200 s and to failed sends with the old CLI. All route v2 failures happened during XRPL EVM node snapshots, before the failover proxy, plus one planned test. Deployment and relaying costs: [doc 10](docs/10-results.md).

---

## 🧪 Failure tests

| Test | What we stopped | Result |
|---|---|---|
| 5.1 | Standalone attestor | Round trips continue with 2 of 3, about 5 s slower |
| 5.2 | Cosmos KMS | Round trips continue; the attestor log names the cause |
| 5.3 | Two attestors of one chain | No quorum, nothing sent on chain; delivered 21 s after restore |
| 5.3b | Relayer start with an attestor down | One warning, then the attestor is dropped until the next restart |
| 5.4 | Quorum until the packet timed out | Refunded on its own once the source chain had quorum again |
| RPC | Our XRPL EVM node, twice a day | Covered by the failover proxy |

Details, logs and the alerts they lead to: [doc 16](docs/16-failure-tests.md).

---

## ⚠️ Limitations

- Two of three attestors per chain run on the relayer host. All keys belong to one operator.
- During XRPL EVM snapshots, in-process attestors read the chain through third-party endpoints.
- Zenith has no public WebSocket, so the Zenith side depends on a polling watcher.
- All traffic is our own canary.

The full list, and what production needs instead, is in [doc 17](docs/17-prototype-summary.md).

---

## 📚 Documentation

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

**Zenith routes monitor**

- [Overview](zenith-monitor/README.md)
- [Methodology](zenith-monitor/docs/01-methodology.md)
- [JSON reference](zenith-monitor/docs/02-json-reference.md)
- [Prometheus metrics](zenith-monitor/docs/03-metrics.md)

**Historical: how the routes were built**

- [1. Architecture (route v1)](docs/01-architecture.md)
- [4. Deploy the IBC stack (route v1)](docs/04-deploy.md)
- [7. Running as services (route v1)](docs/07-services.md)
- [10. Results, addresses and costs (route v1)](docs/10-results.md)
- [12. Route v2, initial stage: current CLI, finality offset 0 and Cosmos KMS](docs/12-route-v2-current-cli-kms.md)
- [13. Incident 27 to 28 Nov 2026 (post-mortem)](docs/13-incident-2026-11-27.md)

---

## 🗂️ Repository layout

| Path | Content |
|---|---|
| `scripts/` | Numbered steps (`01` to `09`), shared `env.sh`, exporter, Zenith fee proxy, XRPL EVM failover proxy |
| `systemd/` | Units and drop-ins for both routes and the standalone attestor |
| `nginx/` | Public metrics endpoint and the attestor gRPC endpoint |
| `dashboard/` | Self-contained HTML/JS section that renders the metrics (live at [cumulo.pro/services/ibc/ibcv2](https://cumulo.pro/services/ibc/ibcv2)) |
| `zenith-monitor/` | Monitor for every Zenith route: methodology, JSON and metrics reference, example script, Prometheus and alert rules |
| `tools/` | EVM address of a KMS key, router activity scan |
| `examples/` | Planned test windows for the exporter |
| `assets/` | Banner, social preview and dashboard screenshots |

---

## 💬 Feedback

Feedback from IBC operators, relayer and attestor runners, and the Zenith and XRPL EVM communities is welcome. Please open an issue in this repository.

Route v1 scripts are adapted from [cosmos/ibc-zenith-poc](https://github.com/cosmos/ibc-zenith-poc) and use the IBC CLI at the commit that PoC was verified against. Route v2 uses the current IBC CLI from [lfdt-ibc/ibc](https://github.com/lfdt-ibc/ibc) and [Cosmos KMS](https://github.com/cosmos/kms). All are Apache-2.0, like this repository ([LICENSE](LICENSE)).

<div align="center">

Built and operated by **[Cumulo](https://cumulo.pro)**

</div>
