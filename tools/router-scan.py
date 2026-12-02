#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Count IBC v2 packet activity on an ICS26 router (read-only, public RPC, stdlib only).

Feasibility probe for an open IBC v2 monitor:
  1. finds how many blocks the RPC accepts per eth_getLogs call;
  2. scans the last DAYS days of SendPacket, WriteAcknowledgement, AckPacket and
     TimeoutPacket events on ROUTER;
  3. prints the counts per route (source client -> destination client, port).

Usage:  RPC=https://rpc.testnet.zenith.network ROUTER=0x... DAYS=30 python3 router-scan.py
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone

RPC = os.environ.get("RPC", "https://rpc.testnet.zenith.network")
ROUTER = os.environ.get("ROUTER", "0x1fc8d1f56abbffa10345f71af671ee87d029c0ff").lower()
DAYS = float(os.environ.get("DAYS", "30"))
TOPICS = {  # keccak of the event signatures in cosmos/ibc-contracts IICS26Router
    "0xab3a4458a269be61dfa43faa33aa7b1f5d570716f83ad078bc2ba5dab039abae": "send",
    "0x76765590e2b799b0506100f8a6610cfecab2c71e8e1f8aa981b099aff0dfdb74": "recv",     # WriteAcknowledgement
    "0xf9bab74bcdb634f4d3dd064cc42a13df056598e1c0336905d2f5750fbfb08b7b": "ack",
    "0x01e5ed58494819ef3f6480dd08e433b7c08ed75c7abdf2c22c6f04b71340a168": "timeout",
}

def call(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"content-type": "application/json",
                                                          "User-Agent": "cumulo-router-scan/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)
    if "error" in res:
        raise RuntimeError(res["error"].get("message", str(res["error"])))
    return res["result"]

def block(n):
    return call("eth_getBlockByNumber", [hex(n), False])

def logs(a, b):
    return call("eth_getLogs", [{"address": ROUTER, "fromBlock": hex(a), "toBlock": hex(b),
                                 "topics": [list(TOPICS)]}])

def word(d, i):
    return int(d[i * 64:(i + 1) * 64], 16)

def string_at(d, off):           # off in bytes
    n = int(d[off * 2:off * 2 + 64], 16)
    return bytes.fromhex(d[off * 2 + 64:off * 2 + 64 + n * 2]).decode(errors="replace")

def packet(data):
    """Packet is the first non-indexed argument in all four events: data word 0 is its offset."""
    d = data[2:]
    p = word(d, 0)                                   # tuple start (bytes)
    w = lambda i: int(d[(p + 32 * i) * 2:(p + 32 * i) * 2 + 64], 16)
    src, dst = string_at(d, p + w(1)), string_at(d, p + w(2))
    port = ""
    try:
        arr = p + w(4)                               # payloads[]
        if int(d[arr * 2:arr * 2 + 64], 16) > 0:
            pl = arr + 32 + int(d[(arr + 32) * 2:(arr + 32) * 2 + 64], 16)
            port = string_at(d, pl + int(d[pl * 2:pl * 2 + 64], 16))
    except Exception:
        pass
    return src, dst, port

def main():
    head = int(call("eth_blockNumber", []), 16)
    t_head = int(block(head)["timestamp"], 16)
    t_old = int(block(head - 1000)["timestamp"], 16)
    bt = max(0.5, (t_head - t_old) / 1000)
    start = max(0, head - int(DAYS * 86400 / bt))
    print(f"rpc {RPC}\nrouter {ROUTER}\nhead {head}, ~{bt:.1f} s per block, scanning {DAYS:g} days from block {start}")

    step = None                                       # 1. largest range the RPC accepts
    for s in (100000, 50000, 10000, 5000, 2000, 1000, 500, 100):
        try:
            logs(max(start, head - s + 1), head); step = s; break
        except Exception as e:
            print(f"  range {s}: refused ({str(e)[:90]})")
    if not step:
        sys.exit("RPC refuses eth_getLogs even for 100 blocks")
    print(f"eth_getLogs accepts {step} blocks per call")

    routes, calls, a, t0 = {}, 0, start, time.time()  # 2. scan
    first = last = None
    while a <= head:
        b = min(head, a + step - 1)
        for attempt in range(3):
            try:
                res = logs(a, b); break
            except Exception as e:
                if attempt == 2: sys.exit(f"failed at {a}-{b}: {e}")
                time.sleep(2)
        calls += 1
        for lg in res:
            kind = TOPICS.get(lg["topics"][0])
            try:
                src, dst, port = packet(lg["data"])
            except Exception:
                src, dst, port = "?", "?", "?"
            key = (src, dst, port)
            routes.setdefault(key, {"send": 0, "recv": 0, "ack": 0, "timeout": 0})[kind] += 1
            n = int(lg["blockNumber"], 16)
            first = n if first is None else min(first, n); last = n if last is None else max(last, n)
        a = b + 1
    print(f"{calls} calls in {time.time() - t0:.0f} s\n")

    if not routes:                                    # 3. report
        print("no packet events in the window"); return
    ts = lambda n: datetime.fromtimestamp(int(block(n)["timestamp"], 16), timezone.utc).strftime("%Y-%m-%d %H:%M")
    print(f"first event {ts(first)} UTC, last event {ts(last)} UTC\n")
    print(f"{'source client':<28} {'dest client':<28} {'port':<14} {'send':>6} {'recv':>6} {'ack':>6} {'tmo':>5}")
    tot = {"send": 0, "recv": 0, "ack": 0, "timeout": 0}
    for (src, dst, port), c in sorted(routes.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"{src[:28]:<28} {dst[:28]:<28} {port[:14]:<14} {c['send']:>6} {c['recv']:>6} {c['ack']:>6} {c['timeout']:>5}")
        for k in tot: tot[k] += c[k]
    print(f"{'total':<72} {tot['send']:>6} {tot['recv']:>6} {tot['ack']:>6} {tot['timeout']:>5}")
    print("\nsend/ack/timeout: packets leaving this chain; recv: packets arriving (WriteAcknowledgement)")

if __name__ == "__main__":
    main()
