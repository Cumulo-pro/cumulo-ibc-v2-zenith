#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""
Zenith fee proxy.

Local JSON-RPC proxy for the Zenith testnet RPC. Every request is forwarded
unchanged, except eth_maxPriorityFeePerGas, which is answered locally with a
fixed tip (1 Gwei by default).

Why: the Zenith node suggests a priority fee of about 500 Gwei while the base
fee is a few wei, and the current IBC CLI always uses the suggested tip, with
no per-chain override. Zenith accepts 1 Gwei, so pointing the CLI at this
proxy cuts deploy and relay costs by several hundred times.

Standard library only. Listens on localhost; do not expose it.

Environment:
  UPSTREAM  upstream RPC URL      (default https://rpc.testnet.zenith.network)
  LISTEN    host:port to bind     (default 127.0.0.1:18547)
  TIP_WEI   tip returned, in wei  (default 1000000000 = 1 Gwei)
  TIMEOUT   upstream timeout, s   (default 30)
"""
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = os.environ.get("UPSTREAM", "https://rpc.testnet.zenith.network")
LISTEN = os.environ.get("LISTEN", "127.0.0.1:18547")
TIP_WEI = int(os.environ.get("TIP_WEI", str(10**9)))
TIMEOUT = float(os.environ.get("TIMEOUT", "30"))
USER_AGENT = "cumulo-zenith-fee-proxy/0.1"

OVERRIDES = {"eth_maxPriorityFeePerGas": hex(TIP_WEI)}

stats = {"forwarded": 0, "overridden": 0, "errors": 0}
stats_lock = threading.Lock()


def count(key, n=1):
    with stats_lock:
        stats[key] += n


def forward(body: bytes):
    req = urllib.request.Request(
        UPSTREAM,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.status, resp.read()


def local_answer(call):
    return {"jsonrpc": "2.0", "id": call.get("id"), "result": OVERRIDES[call["method"]]}


def is_override(call):
    return isinstance(call, dict) and call.get("method") in OVERRIDES


def rpc_error(code, message, id_=None):
    return json.dumps(
        {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}
    ).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, status, data: bytes):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            with stats_lock:
                body = dict(stats, status="ok", upstream=UPSTREAM, tip_wei=TIP_WEI)
            self._send(200, json.dumps(body).encode())
        else:
            self._send(404, b"{}")

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            payload = json.loads(raw)
        except ValueError:
            return self._send(400, rpc_error(-32700, "parse error"))

        try:
            # Single call
            if isinstance(payload, dict):
                if is_override(payload):
                    count("overridden")
                    return self._send(200, json.dumps(local_answer(payload)).encode())
                status, data = forward(raw)
                count("forwarded")
                return self._send(status, data)

            # Batch
            if isinstance(payload, list) and payload:
                local = [local_answer(c) for c in payload if is_override(c)]
                rest = [c for c in payload if not is_override(c)]
                if not local:
                    status, data = forward(raw)
                    count("forwarded", len(payload))
                    return self._send(status, data)
                out = list(local)
                count("overridden", len(local))
                if rest:
                    _, data = forward(json.dumps(rest).encode())
                    count("forwarded", len(rest))
                    upstream = json.loads(data)
                    out += upstream if isinstance(upstream, list) else [upstream]
                return self._send(200, json.dumps(out).encode())

            return self._send(400, rpc_error(-32600, "invalid request"))
        except urllib.error.HTTPError as e:
            count("errors")
            return self._send(e.code, e.read() or rpc_error(-32000, f"upstream HTTP {e.code}"))
        except Exception as e:  # network errors, timeouts, bad upstream JSON
            count("errors")
            return self._send(502, rpc_error(-32000, f"upstream error: {e}"))

    def log_message(self, *args):
        pass


def main():
    host, port = LISTEN.rsplit(":", 1)
    server = ThreadingHTTPServer((host, int(port)), Handler)
    print(f"zenith-fee-proxy listening on {LISTEN}, upstream {UPSTREAM}, tip {TIP_WEI} wei", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
