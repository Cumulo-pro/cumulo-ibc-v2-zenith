# Zenith routes monitor

> **Current.** Public since 14 Dec 2026. Follows Zenith Testnet on chain 936486 since 20 Dec 2026.

**[Live monitor](https://cumulo.pro/services/ibc/zenith-routes)** &nbsp;·&nbsp; **[routes.json](https://ibcv2-metrics.cumulo.me/zenith/routes.json)** &nbsp;·&nbsp; **[Prometheus metrics](https://ibcv2-metrics.cumulo.me/zenith/metrics)** &nbsp;·&nbsp; **[Back to the route](../README.md)**

A public health monitor for every IBC v2 route on **Zenith Testnet** (chain 936486, the EVM layer of the Canton Network). It shows whether each light client is readable and not frozen, who attests for it, which packets are pending and when the route was last used. It measures health, not volume.

This folder documents the monitor: its rules, its open data and ready to use examples. The indexer source code is not included yet. The project is not affiliated with Zenith or Cosmos.

---

## 📊 Live monitor

**[cumulo.pro/services/ibc/zenith-routes](https://cumulo.pro/services/ibc/zenith-routes)** refreshes every minute.

<a href="https://cumulo.pro/services/ibc/zenith-routes">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/zenith-routes-dark.png">
  <img src="../assets/zenith-routes-light.png" alt="Zenith Testnet IBC v2 routes: summary cards and one row per route with status, quorum, client height and packets" width="100%">
</picture>
</a>

- **Summary:** routes, activity in the last 7 days, pending packets, routes that need attention and quorum types.
- **Routes:** status, quorum, client height and last update, packet totals and last activity.
- **Detail per route:** client ids, light client, router and attestor addresses linked to the explorer, threshold, ports, client history and packets per day.
- **Superseded clients:** older clients replaced by a newer client to the same chain on the same router.

<sub>Zenith routes monitor, 20 December 2026. At that date there was one route on the new chain.</sub>

---

## 🧭 Why this project

IBC v2 routes on Zenith usually rely on attestation light clients: a set of operators signs what happened on the other chain. A route can look fine on chain while its attestors, its relayer or its light client have stopped working. This monitor puts those signals in one public place, with the same rules for every route.

We also operate a route, between XRPL EVM Testnet and Zenith, with a 2-of-3 quorum. The rest of [this repository](../README.md) covers it.

---

## 🚦 Route status

| Status | Meaning |
|---|---|
| **Active** | Packet activity in the last 7 days |
| **Idle** | No activity in 7 days. Not a fault: the route is not being used |
| **Stuck** | A packet sent from Zenith without ack or timeout for more than 30 minutes |
| **Expired** | A packet past its timeout and not yet timed out on Zenith |
| **Frozen** | The light client is frozen |
| **Unknown** | The light client could not be read |

What each status implies, and how to read client ages and quorums: [methodology](docs/01-methodology.md).

---

## 🌐 How it works

```mermaid
flowchart LR
  subgraph ZEN["Zenith Testnet (936486)"]
    R["Watched routers"]
    LC["Light clients"]
  end
  RPC["Public JSON-RPC"]
  IDX["Indexer<br/>every minute"]
  R --> RPC
  LC --> RPC
  RPC -- router events, light client views --> IDX
  IDX --> J["routes.json"]
  IDX --> M["Prometheus metrics"]
  J --> W["Public page"]
```

Everything comes from the public Zenith JSON-RPC. No data from the other chains, from relayers or from attestors is used.

---

## 🔌 Use the data

No key and no registration. Responses are cached for 30 seconds, so there is no gain in asking more often.

```bash
# routes that are not active or idle
curl -s https://ibcv2-metrics.cumulo.me/zenith/routes.json \
  | jq '.routes[] | select(.status | IN("stuck","expired","frozen","unknown")) | {client_id, status}'
```

| Example | What it does |
|---|---|
| [`examples/routes.py`](examples/routes.py) | Prints a table of routes in the terminal. Exits with 1 if a route needs attention, with 2 if the data is missing or old |
| [`examples/prometheus.yml`](examples/prometheus.yml) | Scrape configuration |
| [`examples/alerts.yml`](examples/alerts.yml) | Alert rules for stuck, expired, frozen and unreadable routes |

Browser requests are only allowed from cumulo.pro. From another site, read the data on your server.

---

## ⚠️ Limitations

- Packets pending on the other chain towards Zenith are not visible from Zenith alone.
- End to end latency is not measured. It needs data from both chains and is planned for a later phase.
- Only the routers listed in `routers` are watched. A route on another router does not appear. Since the move to chain 936486 that is the Cumulo router.
- If the public Zenith RPC stops answering, the data ages. It says so itself: `stale` and `rpc_up` in the JSON, `zenith_ibc_up` in the metrics.
- This is a testnet. A chain reset wipes contracts and history, as in December 2026. `reset_detected_ts` in the JSON says when the monitor last saw one.

---

## 📚 Documentation

- [1. Methodology](docs/01-methodology.md)
- [2. JSON reference](docs/02-json-reference.md)
- [3. Prometheus metrics](docs/03-metrics.md)

---

## 💬 Feedback

Do you run a route on Zenith, or see something that does not match your own data? Please open an issue in this repository. The wider discussion on IBC monitoring is in [lfdt-ibc/ibc#1515](https://github.com/lfdt-ibc/ibc/issues/1515).
