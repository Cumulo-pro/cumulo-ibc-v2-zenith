#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Print the IBC v2 routes of Zenith Testnet (standard library only).

Usage:  python3 routes.py [URL or file]
Exit codes: 0 all good, 1 a route needs attention, 2 data missing or old.
"""
import json
import sys
import time
import urllib.request

URL = "https://ibcv2-metrics.cumulo.me/zenith/routes.json"
ATTENTION = {"frozen", "stuck", "expired", "unknown"}
MAX_AGE = 600  # seconds


def load(src):
    if not src.startswith("http"):
        with open(src, encoding="utf-8") as f:
            return json.load(f)
    req = urllib.request.Request(src, headers={"User-Agent": "zenith-routes-example/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def ago(ts):
    if not ts:
        return "-"
    s = max(0, time.time() - ts)
    return f"{s / 60:.0f} min ago" if s < 5400 else f"{s / 3600:.0f} h ago" if s < 172800 else f"{s / 86400:.0f} d ago"


def main():
    try:
        data = load(sys.argv[1] if len(sys.argv) > 1 else URL)
        routes = [r for r in data["routes"] if r["status"] != "superseded"]
        rows = [(r["counterparty"]["name"], r["client_id"], r["status"], r["quorum"]["label"],
                 r["packets"]["sent"], r["packets"]["received"], r["packets"]["pending_out"],
                 ago(r["last_activity_ts"])) for r in routes]
        old = data["stale"] or time.time() - data["generated_at"] > MAX_AGE
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"Route data is not available: {e!r}", file=sys.stderr)
        return 2

    head = ("COUNTERPARTY", "CLIENT", "STATUS", "QUORUM", "SENT", "RECV", "PENDING", "LAST ACTIVITY")
    table = [tuple(map(str, r)) for r in [head] + rows]
    width = [max(len(r[i]) for r in table) for i in range(len(head))]
    for r in table:
        print("  ".join(c.ljust(w) for c, w in zip(r, width)).rstrip())

    if old:
        print("\nWarning: the data may be out of date.", file=sys.stderr)
        return 2
    return 1 if any(r["status"] in ATTENTION for r in routes) else 0


if __name__ == "__main__":
    sys.exit(main())
