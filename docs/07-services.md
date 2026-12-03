# 7. Running as services

> **Historical: route v1 services** (retired 2 Dec 2026). Route v2 runs its own units (relayer, watcher, canary, exporter, Zenith fee proxy, XRPL EVM failover proxy, standalone attestor): see [`systemd/`](../systemd/) and docs [12](12-route-v2-current-cli-kms.md), [14](14-standalone-attestor.md) and [15](15-xrpl-failover-proxy.md).

Four systemd units, all running as `ibcv2`, with restart on failure and resource limits. Install them from an admin user.

| Unit | Runs | Limits |
| --- | --- | --- |
| `ibc-zxrpl-relayer` | `ibc relayer run` (relayer + attestors) | 2 GB RAM, 1 CPU |
| `ibc-zxrpl-watcher` | `08-zenith-watcher.sh run`; starts 15 s after the relayer and restarts with it | 256 MB |
| `ibc-zxrpl-exporter` | `ibcv2_exporter.py` on `127.0.0.1:18090` | 256 MB |
| `ibc-zxrpl-canary.timer` | `09-canary.sh` every hour, see [canary](11-canary.md) | 15 min timeout |

First stop the processes started by hand (two active relayers on one database are not supported):

```bash
./scripts/08-zenith-watcher.sh stop && ./scripts/05-relayer.sh stop
```

Then, as admin:

```bash
sudo cp /home/ibcv2/cumulo-zxrpl/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ibc-zxrpl-relayer ibc-zxrpl-watcher ibc-zxrpl-exporter
```

Check:

```bash
pgrep -u ibcv2 -af 'relayer run|zenith-watcher'      # exactly one of each
systemctl status ibc-zxrpl-relayer ibc-zxrpl-watcher ibc-zxrpl-exporter --no-pager | grep -E '●|Active'
journalctl -u ibc-zxrpl-relayer -n 40 --no-pager | grep -E 'readiness|Subscribed|level=ERROR'
journalctl -u ibc-zxrpl-watcher -f
```

From here on use `systemctl`, not the `start`/`stop` commands of scripts 05 and 08.

→ Next: [Metrics and dashboard](08-metrics.md)
