#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Cumulo IBC v2 exporter: Prometheus metrics for an IBC v2 route run with the
ibc CLI relayer. Standard library only. Sources: the relayer SQLite database
(read-only), chain JSON-RPC, the Zenith watcher state files and systemd.
Serves cached metrics; collection runs in the background every INTERVAL seconds."""
import json, os, re, sqlite3, subprocess, threading, time, urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
IBC_HOME = os.environ.get("IBC_HOME", f"{HOME}/.ibc-zxrpl")
IBC_BIN = os.environ.get("IBC_BIN", f"{HOME}/ibc-zenith-poc/bin/ibc")
DB = os.environ.get("IBC_DB", f"{IBC_HOME}/ibc.db")
LOG_DIR = os.environ.get("LOG_DIR", f"{HOME}/cumulo-zxrpl/logs")
LISTEN = os.environ.get("LISTEN", "127.0.0.1:18090")
INTERVAL = int(os.environ.get("INTERVAL", "30"))
LAT_WINDOW = int(os.environ.get("LAT_WINDOW", "20"))
SERVICES = os.environ.get("SERVICES", "ibc-zxrpl-relayer,ibc-zxrpl-watcher").split(",")
CHAINS = {  # chain_id -> (name, rpc, native denom)
    "1449000": ("xrplevm-testnet", os.environ.get("XRPL_RPC", "https://json-rpc.xrpl.cumulo.com.es"), "XRP"),
    "936485": ("zenith-testnet", os.environ.get("ZENITH_RPC", "https://rpc.testnet.zenith.network"), "ZTH"),
}
WATCHED_CHAIN = "936485"
WALLETS = os.environ.get("WALLETS", "deployer,relayer").split(",")

_cache = {"body": "# no data yet\n", "ts": 0}
_addr = {}

def esc(v):
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")

def ts(v):
    """Parse the time formats a Go/SQLite app may store into unix seconds."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e12 else float(v)
    s = str(v).strip()
    try:
        f = float(s); return f / 1000 if f > 1e12 else f
    except ValueError:
        pass
    m = re.match(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(\.\d+)?\s*(Z|[+-]\d\d:?\d\d)?", s)
    if not m:
        return None
    frac = float(m.group(3) or 0)
    tz = m.group(4) or "Z"
    off = 0 if tz == "Z" else (1 if tz[0] == "+" else -1) * (int(tz[1:3]) * 3600 + int(tz[-2:]) * 60)
    base = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return base.timestamp() + frac - off

def rpc(url, method, params=None, timeout=10):
    data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}).encode()
    req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", "User-Agent": "cumulo-ibcv2-exporter/0.1"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        res = json.load(r)
    return res.get("result"), time.time() - t0

def key_addr(alias):
    if alias not in _addr:
        out = subprocess.run([IBC_BIN, "--home", IBC_HOME, "keys", "show", alias],
                             capture_output=True, text=True, timeout=20).stdout
        _addr[alias] = json.loads(out[out.index("{"):])["evmAddress"]
    return _addr[alias]

def collect():
    L = []
    def g(name, help_, rows):
        L.append(f"# HELP {name} {help_}")
        L.append(f"# TYPE {name} gauge")
        for labels, val in rows:
            lab = ",".join(f'{k}="{esc(v)}"' for k, v in labels.items())
            L.append(f"{name}{{{lab}}} {val}" if lab else f"{name} {val}")
    now = time.time()
    name = lambda cid: CHAINS.get(str(cid), (str(cid),))[0]

    # --- packets from the relayer database -----------------------------------
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        c.row_factory = sqlite3.Row
        rows = c.execute("select * from packets").fetchall()
        c.close()
        counts, pend, oldest, last, lat = {}, {}, {}, {}, {}
        for r in rows:
            src, dst = str(r["source_chain_id"]), str(r["destination_chain_id"])
            route = {"src": name(src), "dst": name(dst), "client": r["packet_source_client_id"]}
            key = tuple(route.items())
            counts[key + (("status", r["status"]),)] = counts.get(key + (("status", r["status"]),), 0) + 1
            sent = ts(r["source_tx_time"]) or ts(r["created_at"])
            done = r["ack_tx_hash"] or r["timeout_tx_hash"]
            if not done:
                pend[key] = pend.get(key, 0) + 1
                if sent: oldest[key] = max(oldest.get(key, 0), now - sent)
            if sent: last[key] = max(last.get(key, 0), sent)
            recv, ack = ts(r["recv_tx_time"]), ts(r["ack_tx_time"])
            if sent and ack and r["ack_tx_hash"]:
                lat.setdefault(key, []).append((sent, (recv - sent) if recv else None, ack - sent))
        for k in last:
            pend.setdefault(k, 0); oldest.setdefault(k, 0)
        g("ibcv2_packets", "Packets known to the relayer by route and status", [(dict(k), v) for k, v in counts.items()])
        g("ibcv2_packets_pending", "Packets without ack or timeout yet", [(dict(k), v) for k, v in pend.items()])
        g("ibcv2_oldest_pending_seconds", "Age of the oldest pending packet", [(dict(k), round(v, 1)) for k, v in oldest.items()])
        g("ibcv2_last_packet_timestamp_seconds", "Send time of the latest packet", [(dict(k), int(v)) for k, v in last.items()])
        lr, la, aa = [], [], []
        for k, items in lat.items():
            items.sort()
            s, rcv, ackd = items[-1]
            if rcv is not None: lr.append((dict(k), round(rcv, 1)))
            la.append((dict(k), round(ackd, 1)))
            w = [x[2] for x in items[-LAT_WINDOW:]]
            aa.append((dict(k), round(sum(w) / len(w), 1)))
        g("ibcv2_last_packet_recv_seconds", "Send to recv of the latest completed packet", lr)
        g("ibcv2_last_packet_ack_seconds", "Send to ack (full cycle) of the latest completed packet", la)
        g("ibcv2_avg_packet_ack_seconds", f"Mean send to ack over the last {LAT_WINDOW} completed packets", aa)
        g("ibcv2_db_up", "Relayer database readable", [({}, 1)])
    except Exception as e:
        g("ibcv2_db_up", f"Relayer database readable ({esc(e)[:80]})", [({}, 0)])

    # --- chains and wallets ------------------------------------------------------
    up, height, lat_rpc, bal = [], [], [], []
    heads = {}
    for cid, (cname, url, denom) in CHAINS.items():
        try:
            h, dt = rpc(url, "eth_blockNumber")
            heads[cid] = int(h, 16)
            up.append(({"chain": cname}, 1)); height.append(({"chain": cname}, heads[cid]))
            lat_rpc.append(({"chain": cname}, round(dt, 3)))
            for w in WALLETS:
                a = key_addr(w)
                b, _ = rpc(url, "eth_getBalance", [a, "latest"])
                bal.append(({"chain": cname, "wallet": w, "address": a, "denom": denom}, int(b, 16) / 1e18))
        except Exception:
            up.append(({"chain": cname}, 0))
    g("ibcv2_chain_up", "Chain JSON-RPC answering", up)
    g("ibcv2_chain_height", "Latest block height", height)
    g("ibcv2_rpc_latency_seconds", "eth_blockNumber round trip", lat_rpc)
    g("ibcv2_wallet_balance", "Native balance of lab wallets", bal)

    # --- Zenith watcher state ----------------------------------------------------
    try:
        bfile = f"{LOG_DIR}/zenith-watcher.block"
        blk = int(open(bfile).read().strip())
        g("ibcv2_watcher_last_block", "Last Zenith block scanned by the watcher", [({}, blk)])
        g("ibcv2_watcher_state_age_seconds", "Seconds since the watcher last advanced", [({}, round(now - os.path.getmtime(bfile), 1))])
        if WATCHED_CHAIN in heads:
            g("ibcv2_watcher_lag_blocks", "Zenith head minus last scanned block", [({}, heads[WATCHED_CHAIN] - blk)])
        rq = f"{LOG_DIR}/zenith-watcher.retry"
        g("ibcv2_watcher_retry_queue", "Zenith sends waiting for a relay retry",
          [({}, sum(1 for l in open(rq) if l.strip()) if os.path.exists(rq) else 0)])
    except Exception:
        pass

    # --- services ------------------------------------------------------------------
    svc = []
    for s in SERVICES:
        try:
            ok = subprocess.run(["systemctl", "is-active", "--quiet", s], timeout=5, stderr=subprocess.DEVNULL).returncode == 0
        except Exception:
            ok = False
        svc.append(({"service": s}, int(ok)))
    g("ibcv2_service_up", "systemd unit active", svc)
    g("ibcv2_exporter_last_collect_timestamp_seconds", "When metrics were last collected", [({}, int(now))])
    return "\n".join(L) + "\n"

def loop():
    while True:
        try:
            _cache["body"], _cache["ts"] = collect(), time.time()
        except Exception as e:
            _cache["body"] = f"# collect error: {esc(e)}\n"
        time.sleep(INTERVAL)

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip("/") in ("/metrics", ""):
            body = _cache["body"].encode()
            self.send_response(200); self.send_header("Content-Type", "text/plain; version=0.0.4")
        elif self.path == "/health":
            fresh = time.time() - _cache["ts"] < 3 * INTERVAL
            body = b"ok\n" if fresh else b"stale\n"
            self.send_response(200 if fresh else 503); self.send_header("Content-Type", "text/plain")
        else:
            body = b"not found\n"; self.send_response(404)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a):
        pass

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "once":
        print(collect(), end=""); sys.exit(0)
    threading.Thread(target=loop, daemon=True).start()
    host, port = LISTEN.rsplit(":", 1)
    ThreadingHTTPServer((host, int(port)), H).serve_forever()
