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
SERVICES = os.environ.get("SERVICES", "ibc-zxrpl-relayer,ibc-zxrpl-watcher,ibc-zxrpl-canary.timer").split(",")
CHAINS = {  # chain_id -> (name, rpc, native denom)
    "1449000": ("xrplevm-testnet", os.environ.get("XRPL_RPC", "https://json-rpc.xrpl.cumulo.com.es"), "XRP"),
    "936486": ("zenith-testnet", os.environ.get("ZENITH_RPC", "https://rpc.testnet.zenith.network"), "ZTH"),
}
WATCHED_CHAIN = "936486"
# Optional: re-export selected metrics from the current IBC CLI's own /metrics
# (signer latency per signer, attestations, event stream health, gas). Empty = off.
CLI_METRICS = os.environ.get("CLI_METRICS", "")
CLI_KEEP = re.compile(r"^(?:# (?:HELP|TYPE) )?(signer_operation_\w*|attestation_\w*|attestor_\w*|packet_event_stream_up|"
                      r"packet_poll_last_success_timestamp_seconds|excessive_relay_latency_total|evm_gas_\w*|latest_height\w*)\b")
CLI_NOISE = re.compile(r',?otel_scope_(?:name|schema_url|version)="[^"]*"')
WALLETS = os.environ.get("WALLETS", "deployer,relayer").split(",")
# Attestor quorum view (needs CLI_METRICS). Threshold per chain, e.g. "1449000=2,936486=2";
# signer kind per remote attestor, e.g. "attestor-1449000-1=kms" (default: local).
QUORUM = dict(x.split("=", 1) for x in os.environ.get("QUORUM", "").split(",") if "=" in x)
ATTESTOR_SIGNERS = dict(x.split("=", 1) for x in os.environ.get("ATTESTOR_SIGNERS", "").split(",") if "=" in x)
RELAYER_UNIT = os.environ.get("RELAYER_UNIT", next((x for x in SERVICES if "relayer" in x), ""))
CHAIN_LABEL = {"1449000": "XRPL EVM Testnet", "936486": "Zenith Testnet"}
ATT_STATE = os.environ.get("ATT_STATE", f"{LOG_DIR}/exporter-attestors.state.json")
# Planned tests: JSON list of {"start": unix, "end": unix, "note": "..."}; canary runs
# inside a window are shown as planned and never counted as incidents.
PLANNED_FILE = os.environ.get("PLANNED_FILE", f"{LOG_DIR}/planned.json")

_cache = {"body": "# no data yet\n", "ts": 0, "attestors": None}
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


    # --- synthetic round trips (09-canary.sh) ------------------------------------
    try:
        runs = []
        with open(f"{LOG_DIR}/canary.jsonl") as f:
            for line in f:
                try: runs.append(json.loads(line))
                except ValueError: pass
        if runs:
            last = max(runs, key=lambda r: r.get("ts", 0))
            pw = planned_windows()
            runs = [r for r in runs if r.get("ok") or not planned_note(r, pw)] or runs
            day = [r for r in runs if now - r.get("ts", 0) <= 86400]
            okd = sum(1 for r in day if r.get("ok"))
            g("ibcv2_canary_last_success", "1 if the last synthetic round trip succeeded", [({}, int(bool(last.get("ok"))))])
            g("ibcv2_canary_last_timestamp_seconds", "Start time of the last synthetic round trip", [({}, int(last.get("ts", 0)))])
            g("ibcv2_canary_last_leg_seconds", "Duration of each leg of the last synthetic round trip",
              [({"leg": "xrplevm-to-zenith"}, last["out"]["secs"]), ({"leg": "zenith-to-xrplevm"}, last["ret"]["secs"])])
            g("ibcv2_canary_runs_24h", "Synthetic round trips in the last 24 h by result",
              [({"result": "success"}, okd), ({"result": "failure"}, len(day) - okd)])
            g("ibcv2_canary_success_ratio_24h", "Share of successful synthetic round trips in the last 24 h",
              [({}, round(okd / len(day), 4) if day else 0)])
            v = canary_view(canary_runs(), now)
            g("ibcv2_canary_consecutive_failures", "Failed synthetic round trips in a row, 0 if the last one succeeded",
              [({}, v["consecutive_failures"])])
            g("ibcv2_canary_incident_ongoing", "1 if the route is in an incident (last run failed)",
              [({}, int(v["consecutive_failures"] > 0))])
            g("ibcv2_canary_incidents_7d", "Incidents (streaks of failed runs) in the last 7 days",
              [({}, len(v["incidents_7d"]))])
            g("ibcv2_canary_success_ratio_7d", "Share of successful synthetic round trips in the last 7 days",
              [({}, round(sum(1 for r in runs if now - r.get("ts", 0) <= 604800 and r.get("ok")) /
                         max(1, sum(1 for r in runs if now - r.get("ts", 0) <= 604800)), 4))])
    except FileNotFoundError:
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
    if CLI_METRICS:
        try:
            with urllib.request.urlopen(CLI_METRICS, timeout=5) as resp:
                cli = resp.read().decode()
            kept = [CLI_NOISE.sub("", l).replace("{,", "{") for l in cli.splitlines() if CLI_KEEP.match(l)]
            L.extend(kept)
            g("ibcv2_cli_metrics_up", "IBC CLI metrics endpoint readable", [({}, 1)])
            try:
                v = attestor_view(cli, now)
                _cache["attestors"] = v
                attestor_gauges(g, v)
            except Exception as e:
                L.append(f"# attestor view error: {esc(e)[:120]}")
        except Exception:
            g("ibcv2_cli_metrics_up", "IBC CLI metrics endpoint readable", [({}, 0)])
    g("ibcv2_exporter_last_collect_timestamp_seconds", "When metrics were last collected", [({}, int(now))])
    return "\n".join(L) + "\n"

def canary_runs():
    runs = []
    try:
        with open(f"{LOG_DIR}/canary.jsonl") as f:
            for line in f:
                try: runs.append(json.loads(line))
                except ValueError: pass
    except FileNotFoundError:
        pass
    return sorted(runs, key=lambda r: r.get("ts", 0))

def canary_view(runs, now, window=7 * 86400, recent=48):
    """Public JSON for the dashboard: recent runs, current status and incidents.
    An incident is a streak of consecutive failed runs; it is ongoing until a run succeeds."""
    def leg(r, k):
        x = r.get(k) or {}
        return {"state": x.get("state"), "secs": x.get("secs")}
    pw = planned_windows()
    for r in runs:
        n = planned_note(r, pw)
        if n: r["_planned"] = n
    real = [r for r in runs if not (r.get("_planned") and not r.get("ok"))]   # planned failures never count
    win = [r for r in real if now - r.get("ts", 0) <= window]
    incidents, cur = [], None
    for r in win:
        if not r.get("ok"):
            if cur is None:
                cur = {"start": r.get("ts"), "end": None, "failed_runs": 0}
            cur["failed_runs"] += 1
        elif cur is not None:
            cur["end"] = r.get("ts"); incidents.append(cur); cur = None
    if cur is not None:
        incidents.append(cur)
    for i in incidents:
        i["duration_secs"] = (i["end"] or int(now)) - i["start"]
        i["ongoing"] = i["end"] is None
    streak = 0
    for r in reversed(real):
        if r.get("ok"): break
        streak += 1
    planned_7d = sum(1 for w in pw if any(w["start"] <= r.get("ts", 0) <= w["end"] and now - r.get("ts", 0) <= window
                                           for r in runs))
    status = "unknown" if not real else ("ok" if streak == 0 else ("degraded" if streak < 3 else "down"))
    return {
        "generated_at": int(now),
        "status": status,
        "consecutive_failures": streak,
        "last_success_ts": next((r.get("ts") for r in reversed(runs) if r.get("ok")), None),
        "runs": [dict({"ts": r.get("ts"), "ok": bool(r.get("ok")), "out": leg(r, "out"), "ret": leg(r, "ret")},
                      **({"planned": True, "note": r["_planned"]} if r.get("_planned") else {}))
                 for r in runs[-recent:]],
        "incidents_7d": list(reversed(incidents)),
        "planned_7d": planned_7d,
    }

def planned_windows():
    try:
        with open(PLANNED_FILE) as f:
            return [w for w in json.load(f) if isinstance(w, dict) and "start" in w and "end" in w]
    except (FileNotFoundError, ValueError):
        return []

def planned_note(r, windows):
    t = r.get("ts", 0)
    return next((w.get("note") or "Planned test" for w in windows if w["start"] <= t <= w["end"]), None)

PROM = re.compile(r'^(\w+)\{([^}]*)\}\s+(\S+)')
LAB = re.compile(r'(\w+)="([^"]*)"')

def configured_attestors():
    """Attestor names and types from the relayer config (attestors: block only; keys live elsewhere)."""
    out, cur, inside = [], None, False
    try:
        lines = open(f"{IBC_HOME}/ibc.yml").read().splitlines()
    except OSError:
        return out
    for l in lines:
        if re.match(r"^attestors:\s*$", l):
            inside = True; continue
        if inside and re.match(r"^\S", l) and not l.startswith("-"):
            break
        if not inside:
            continue
        if l.startswith("- "):
            cur = {}; out.append(cur); l = "  " + l[2:]
        m = re.match(r"^\s+(name|type|chainId):\s*\"?([^\"#\s]+)", l)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2)
    for a in out:
        if "chainId" not in a:
            m = re.match(r"attestor-(\d+)-", a.get("name", ""))
            if m: a["chainId"] = m.group(1)
    return [a for a in out if a.get("name") and a.get("chainId")]

def relayer_started():
    if not RELAYER_UNIT:
        return None
    try:
        v = subprocess.run(["systemctl", "show", RELAYER_UNIT, "-p", "ActiveEnterTimestamp", "--value", "--timestamp=unix"],
                           capture_output=True, text=True, timeout=5).stdout.strip()
        return int(v.lstrip("@")) if v.lstrip("@").isdigit() else None
    except Exception:
        return None

def attestor_view(cli, now):
    """Quorum margin per chain. Raw CLI counters restart with the relayer, so they describe the
    attestors in use since the last relayer start; cumulative totals are kept in a state file."""
    raw = {}   # attestor -> [ok, error] since relayer start
    seen = {}  # attestor -> chain it watches, as reported by the CLI
    for line in cli.splitlines():
        m = PROM.match(line)
        if not m or m.group(1) != "attestor_operation_milliseconds_count":
            continue
        lab = dict(LAB.findall(m.group(2)))
        res = "ok" if lab.get("result") == "ok" else "error"
        if lab.get("chain_id"): seen[lab.get("attestor", "?")] = lab["chain_id"]
        raw.setdefault(lab.get("attestor", "?"), [0, 0])[res == "error"] += float(m.group(3))
    try:
        st = json.load(open(ATT_STATE))
    except (FileNotFoundError, ValueError):
        st = {}
    started = relayer_started()
    for name, (ok, err) in raw.items():
        a = st.setdefault(name, {"ok_total": 0, "error_total": 0, "last_ok_ts": None, "last_error_ts": None,
                                 "prev_ok": 0, "prev_err": 0})
        restarted = ok < a["prev_ok"] or err < a["prev_err"] or (started and started != st.get("_started"))
        d_ok = ok if restarted else ok - a["prev_ok"]
        d_err = err if restarted else err - a["prev_err"]
        if d_ok > 0: a["ok_total"] += int(d_ok); a["last_ok_ts"] = int(now)
        if d_err > 0: a["error_total"] += int(d_err); a["last_error_ts"] = int(now)
        a["prev_ok"], a["prev_err"] = ok, err
        if name in seen: a["chain"] = seen[name]
    for name, a in st.items():   # attestors that vanished from the counters: relayer restarted without them
        if not name.startswith("_") and name not in raw:
            a["prev_ok"] = a["prev_err"] = 0
    st["_started"] = started
    tmp = ATT_STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, ATT_STATE)

    chains = {}
    for a in configured_attestors():
        # Remote attestors have no chainId in the config and their name may carry an old chain id
        # (names outlive a chain id change), so the chain reported by the CLI goes first.
        cid = st.get(a["name"], {}).get("chain") or a["chainId"]
        chains.setdefault(cid, []).append(a)
    out = []
    for cid, atts in chains.items():
        traffic = any(raw.get(a["name"], [0, 0])[0] > 0 for a in atts)
        rows = []
        for a in atts:
            ok, err = raw.get(a["name"], [0, 0])
            s = st.get(a["name"], {})
            if ok == 0 and err == 0:
                state = "absent" if traffic else "unknown"
            elif err > 0 and (ok == 0 or (s.get("last_error_ts") or 0) > (s.get("last_ok_ts") or 0)):
                state = "error"
            else:
                state = "ok"
            kind = "remote" if a.get("type") == "remote" else "local"
            rows.append({"name": a["name"], "kind": kind,
                         "signer": ATTESTOR_SIGNERS.get(a["name"], "local"), "state": state,
                         "ok_total": s.get("ok_total", 0), "error_total": s.get("error_total", 0),
                         "last_ok_ts": s.get("last_ok_ts"), "last_error_ts": s.get("last_error_ts")})
        thr = int(QUORUM[cid]) if cid in QUORUM else None
        active = sum(1 for r in rows if r["state"] == "ok")
        if not traffic or thr is None:
            status, margin = "unknown", (active - thr if thr is not None and traffic else None)
        else:
            margin = active - thr
            status = "no_quorum" if margin < 0 else ("degraded" if margin == 0 else "ok")
        out.append({"chain_id": cid, "name": CHAIN_LABEL.get(cid, cid), "threshold": thr,
                    "configured": len(rows), "active": active, "margin": margin, "status": status,
                    "attestors": sorted(rows, key=lambda r: r["name"])})
    return {"updated": int(now), "relayer_started_ts": started, "chains": out}

def attestor_gauges(g, v):
    code = {"ok": 1, "error": 2, "absent": 3, "unknown": 0}
    g("ibcv2_attestor_state", "Attestor state since relayer start: 1 ok, 2 error, 3 absent (not in use), 0 unknown",
      [({"chain": c["chain_id"], "attestor": a["name"]}, code[a["state"]]) for c in v["chains"] for a in c["attestors"]])
    g("ibcv2_attestor_operations_total", "Attestor operations seen by the relayer, cumulative across relayer restarts",
      [({"chain": c["chain_id"], "attestor": a["name"], "result": k}, a[f"{k}_total"])
       for c in v["chains"] for a in c["attestors"] for k in ("ok", "error")])
    g("ibcv2_attestors_active", "Attestors answering per chain", [({"chain": c["chain_id"]}, c["active"]) for c in v["chains"]])
    g("ibcv2_quorum_margin", "Active attestors minus threshold (0 = no spare attestor)",
      [({"chain": c["chain_id"]}, c["margin"]) for c in v["chains"] if c["margin"] is not None])
    if v["relayer_started_ts"]:
        g("ibcv2_relayer_started_timestamp_seconds", "When the relayer unit last started", [({}, v["relayer_started_ts"])])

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
        elif self.path.split("?")[0].rstrip("/") == "/canary.json":
            body = json.dumps(canary_view(canary_runs(), time.time())).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "max-age=30")
        elif self.path.split("?")[0].rstrip("/") == "/attestors.json":
            v = _cache.get("attestors")
            if v is None:
                body = b'{"error":"no attestor data"}'; self.send_response(404)
            else:
                body = json.dumps(v).encode(); self.send_response(200)
            self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "max-age=30")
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
