#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""
XRPL EVM failover proxy.

Local JSON-RPC proxy in front of our own XRPL EVM node. While the node is
healthy every call goes to it. When it stops answering, or falls behind the
public endpoints, calls go to the best third-party endpoints picked by the
Cumulo endpoints API (/v1/<chain>/evm/rank, need=logs, preset=relayer). When
the node is back and caught up, traffic returns to it.

Why: the node is stopped for about 16 minutes every 12 hours to take a
snapshot. Relayers, watchers and canaries talk to this proxy over HTTP and keep
working; WebSocket subscriptions still go to the node directly and their
clients fall back to polling.

Rules for fallbacks:
  - never an endpoint operated by Cumulo (they share the node that is down)
  - must support eth_getLogs (need=logs), be fresh (checkedAt) and in sync
  - eth_chainId is verified before an endpoint is used

Standard library only. Bind to localhost only.

Environment:
  PRIMARY        our node                         (http://127.0.0.1:8542)
  LISTEN         host:port                        (127.0.0.1:18548)
  API            endpoints API base               (https://endpoints-api.cumulo.com.es)
  CHAIN          API chain slug                   (xrplevm-testnet)
  CHAIN_ID       expected eth_chainId, decimal    (1449000)
  MAX_LAG        blocks the node may trail the best fallback before failing over (5)
  CHECK_SECS     health check interval            (10)
  API_REFRESH    seconds between API refreshes    (60)
  MAX_AGE        max age of an API measurement, seconds (900)
  TIMEOUT        upstream timeout, seconds         (20)
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PRIMARY = os.environ.get("PRIMARY", "http://127.0.0.1:8542")
LISTEN = os.environ.get("LISTEN", "127.0.0.1:18548")
API = os.environ.get("API", "https://endpoints-api.cumulo.com.es").rstrip("/")
CHAIN = os.environ.get("CHAIN", "xrplevm-testnet")
CHAIN_ID = int(os.environ.get("CHAIN_ID", "1449000"))
MAX_LAG = int(os.environ.get("MAX_LAG", "5"))
CHECK_SECS = float(os.environ.get("CHECK_SECS", "10"))
API_REFRESH = float(os.environ.get("API_REFRESH", "60"))
MAX_AGE = float(os.environ.get("MAX_AGE", "900"))
TIMEOUT = float(os.environ.get("TIMEOUT", "20"))
USER_AGENT = "cumulo-xrpl-failover-proxy/0.1"
ALLOW_HTTP = os.environ.get("ALLOW_HTTP") == "1"   # tests only: accept plain-http fallbacks

lock = threading.Lock()
state = {
    "primary_up": True,          # optimistic until the first check
    "primary_head": None,
    "fallback_head": None,
    "fallbacks": [],             # [{"id", "url"}], best first, chain id verified
    "api_ok": False,
    "api_checked": 0,
    "since": time.time(),        # when primary_up last changed
}
counters = {"primary": 0, "fallback": 0, "failovers": 0, "errors": 0}
verified_chain = {}              # url -> True/False


def log(msg):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg, flush=True)


def post(url, body, timeout):
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def rpc(url, method, timeout=5):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": []}).encode()
    _, data = post(url, body, timeout)
    return json.loads(data)["result"]


def head_of(url):
    try:
        return int(rpc(url, "eth_blockNumber"), 16)
    except Exception:
        return None


def chain_ok(url):
    if url not in verified_chain:
        try:
            verified_chain[url] = int(rpc(url, "eth_chainId"), 16) == CHAIN_ID
        except Exception:
            return False   # not cached: retry on the next refresh
        if not verified_chain[url]:
            log(f"fallback {url} rejected: wrong chain id")
    return verified_chain[url]


def age_secs(iso):
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - t).total_seconds()
    except Exception:
        return 1e9


def refresh_fallbacks():
    url = f"{API}/v1/{CHAIN}/evm/rank?need=logs&preset=relayer&limit=10"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        picked = []
        for e in data.get("endpoints", []):
            if e.get("operatedByCumulo"):
                continue
            if age_secs(e.get("checkedAt") or "") > MAX_AGE:
                continue
            lag = e.get("lagBlocks")
            if lag is not None and lag > MAX_LAG:
                continue
            u = (e.get("url") or "").rstrip("/")
            if (u.startswith("https://") or (ALLOW_HTTP and u.startswith("http://"))) and chain_ok(u):
                picked.append({"id": e.get("id"), "url": u})
        with lock:
            before = [f["id"] for f in state["fallbacks"]]
            if picked or not state["fallbacks"]:
                state["fallbacks"] = picked[:3]
            after = [f["id"] for f in state["fallbacks"]]
        if after != before:
            log(f"fallbacks: {', '.join(after) or 'none'}")
        with lock:
            state["api_ok"] = True
            state["api_checked"] = time.time()
    except Exception as ex:
        with lock:
            state["api_ok"] = False   # keep the last good list
        log(f"endpoints API unavailable ({ex}); keeping {len(state['fallbacks'])} cached fallbacks")


def set_primary(up, why):
    with lock:
        if state["primary_up"] == up:
            return
        state["primary_up"] = up
        state["since"] = time.time()
        if not up:
            counters["failovers"] += 1
    log(("primary back: " if up else "FAILOVER, primary down: ") + why)


def health_loop():
    last_api = 0
    while True:
        if time.time() - last_api >= API_REFRESH:
            refresh_fallbacks(); last_api = time.time()
        ph = head_of(PRIMARY)
        with lock:
            fbs = list(state["fallbacks"])
        fh = head_of(fbs[0]["url"]) if fbs else None
        with lock:
            state["primary_head"], state["fallback_head"] = ph, fh
        if ph is None:
            set_primary(False, "no answer")
        elif fh is not None and fh - ph > MAX_LAG:
            set_primary(False, f"{fh - ph} blocks behind")
        else:
            set_primary(True, f"head {ph}" + (f", fallback {fh}" if fh else ""))
        time.sleep(CHECK_SECS)


def upstreams():
    with lock:
        fbs = [f["url"] for f in state["fallbacks"]]
        return ([PRIMARY] + fbs) if state["primary_up"] else (fbs + [PRIMARY])


def rpc_error(code, message):
    return json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": message}}).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, status, data, ctype="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        with lock:
            snap = dict(state, counters=dict(counters))
        if self.path == "/health":
            self._send(200, json.dumps(snap).encode())
        elif self.path == "/metrics":
            lines = [
                "# HELP xrpl_proxy_primary_up 1 if our own node is serving traffic",
                "# TYPE xrpl_proxy_primary_up gauge",
                f"xrpl_proxy_primary_up {int(snap['primary_up'])}",
                "# HELP xrpl_proxy_fallbacks Healthy third-party fallbacks available",
                "# TYPE xrpl_proxy_fallbacks gauge",
                f"xrpl_proxy_fallbacks {len(snap['fallbacks'])}",
                "# HELP xrpl_proxy_api_up 1 if the endpoints API answered on the last refresh",
                "# TYPE xrpl_proxy_api_up gauge",
                f"xrpl_proxy_api_up {int(snap['api_ok'])}",
                "# HELP xrpl_proxy_requests_total Requests served, by upstream type",
                "# TYPE xrpl_proxy_requests_total counter",
                f'xrpl_proxy_requests_total{{upstream="primary"}} {snap["counters"]["primary"]}',
                f'xrpl_proxy_requests_total{{upstream="fallback"}} {snap["counters"]["fallback"]}',
                "# HELP xrpl_proxy_failovers_total Times traffic moved away from our node",
                "# TYPE xrpl_proxy_failovers_total counter",
                f"xrpl_proxy_failovers_total {snap['counters']['failovers']}",
                "# HELP xrpl_proxy_errors_total Requests that failed on every upstream",
                "# TYPE xrpl_proxy_errors_total counter",
                f"xrpl_proxy_errors_total {snap['counters']['errors']}",
            ]
            self._send(200, ("\n".join(lines) + "\n").encode(), "text/plain; version=0.0.4")
        else:
            self._send(404, b"{}")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        last = None
        for i, up in enumerate(upstreams()):
            try:
                status, data = post(up, body, TIMEOUT)
                with lock:
                    counters["primary" if up == PRIMARY else "fallback"] += 1
                return self._send(status, data)
            except urllib.error.HTTPError as e:
                last = e
                if e.code < 500 and e.code != 429:
                    return self._send(e.code, e.read() or rpc_error(-32000, f"upstream HTTP {e.code}"))
            except Exception as e:   # connection refused, timeout, reset
                last = e
                if up == PRIMARY:
                    set_primary(False, f"request failed ({e.__class__.__name__})")
        with lock:
            counters["errors"] += 1
        return self._send(502, rpc_error(-32000, f"all upstreams failed: {last}"))

    def log_message(self, *args):
        pass


def main():
    # Bind first: the relayers may call us the moment systemd starts the unit. Requests go to
    # the primary until the health loop (which loads the fallbacks on its first pass) decides otherwise.
    host, port = LISTEN.rsplit(":", 1)
    server = ThreadingHTTPServer((host, int(port)), Handler)
    threading.Thread(target=health_loop, daemon=True).start()
    log(f"xrpl-failover-proxy on {LISTEN}, primary {PRIMARY}, chain {CHAIN} ({CHAIN_ID}), fallbacks loading in background")
    server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
