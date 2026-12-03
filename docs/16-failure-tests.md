# 16. Deliberate failure tests (phase 5)

> **Current.** Tests run on route v2 on 1 and 2 Dec 2026.

Route v2 runs a 2-of-3 attestation quorum in each direction. For each chain, one attestor runs standalone on another provider. The other two run inside the relayer process. On the XRPL EVM side, the standalone attestor signs through a Cosmos KMS on a third host (docs 12 and 14).

On 1 and 2 Dec 2026 we broke that setup on purpose, one piece at a time, to see how the relayer behaves, what it logs and which metric tells us. Every test used the hourly canary (doc 11), triggered by hand, as the traffic.

## Summary

| Test | What we stopped | Result |
| --- | --- | --- |
| 5.1 | Standalone attestor (attestor 1 of both chains) | Round trip OK with 2 of 3. About 5 s slower |
| 5.2 | Cosmos KMS only | Round trip OK with 2 of 3. The XRPL EVM attestor answers heights but cannot sign |
| 5.3 | Two XRPL EVM attestors | No quorum. Nothing sent on chain. Packet delivered 21 s after restore |
| 5.3b | Relayer started while an attestor was down | **One warning at startup, then the attestor is dropped and never retried until the next relayer restart** |
| 5.4 | Quorum broken until the packet timed out | Neither delivered nor refunded while the source chain has no quorum. Refunded on its own once quorum returned |
| RPC | Our XRPL EVM node, stopped twice a day for snapshots | Covered by the failover proxy (doc 15), except a relayer **starting** during the window: see below |

## 5.1 Standalone attestor down

`systemctl stop ibc-attestor` on the attestor host. The relayer reached it through nginx, which answered 502.

- The canary passed: out 32 s, back 40 s. The same day's normal range was 23 to 33 s and 31 to 35 s.
- The relayer logs a WARN per attestation, naming the attestor and the reason:
  ```
  Attestation quorum met with some attestors excluded signatures=2 attestors=3 threshold=2
    reasons="attestor \"attestor-1449000-1\": unavailable: HTTP status 502 Bad Gateway"
  ```
- `attestor_operation_milliseconds_count{result="error"}` grows per attestor and per operation (`latest_height`, `packet_attestation`, `state_attestation`).
- The 502 tells "service down behind nginx" apart from network or TLS problems, which fail differently.

## 5.2 KMS down

`systemctl stop cosmos-kms` on the KMS host. The standalone attestor stayed up.

- The canary passed with 2 of 3.
- Only XRPL EVM signing failed: `packet_attestation` and `state_attestation` errors grew; `latest_height` did not. The Zenith attestor on the same host kept signing with its local key.
- From the relayer the cause is opaque: `internal: internal server error`.
- The attestor itself is precise:
  ```
  ERROR msg=PacketAttestation err="sign packet attestation: sign request failed: rpc error:
    code = Unavailable desc = ... dial tcp <kms-host>:9443: connect: connection refused"
  ```
  and its metrics name the signer: `signer_operation_milliseconds_count{signer="kms-attestor-1449000-1",type="remote",result="error"}`.

## 5.3 Quorum broken

To take a second XRPL EVM attestor down without touching keys, we changed one in-process attestor in the relayer config to a remote one pointing at a closed port. We backed up the config and changed only that block:

```yaml
- name: attestor-1449000-2
  type: remote
  grpc: https://127.0.0.1:1
```

Then we restarted the relayer, stopped the standalone attestor and sent the canary. One attestor of 3 against a threshold of 2.

- The relayer retries every second at ERROR level, and **sends nothing on chain**, so no gas is wasted:
  ```
  Checking send tx finality ... sequence=75
    err="resolving latest provable height: latest height quorum not met: got 1 of 2 required responses ..."
  ```
- The canary gave up after 217 s with the outbound packet PENDING. The packet timeout of `ibc tx ift send` is 15 minutes (CLI default), which sets the time to restore.
- After restoring the config and restarting the relayer, it picked the packet up from its database and finished it on its own:

| UTC | Event |
| --- | --- |
| 15:57:35 | Canary sends packet 75; no quorum |
| 16:02:01 | Config restored, relayer restarted |
| 16:02:09 | recv submitted on Zenith (attestors 2 and 3) |
| 16:02:15 | ack submitted on XRPL EVM |
| 16:02:22 | `Transfer complete ... status=COMPLETE_WITH_ACK` |

## 5.3b Relayer start with an attestor down

At startup the relayer resolves every remote attestor once. One that does not answer is skipped:

```
WARN msg="Skipping unresolvable configured attestor" name=attestor-1449000-1 type=remote err="unavailable: HTTP status 502 Bad Gateway"
```

We then started the standalone attestor again and sent a canary. It passed, but the relayer never contacted attestor 1: no metrics, no log lines, no "excluded" warning. The relayer had run 2-of-2 since its start, with no spare attestor. The only trace was the single startup warning above; nothing in later logs or metrics showed it. Only another relayer restart brought it back to 3 of 3.

This matters because relayers restart routinely (upgrades, reboots, and here twice a day after the XRPL EVM snapshot). A restart while one attestor is briefly down leaves the route one failure away from losing quorum until the next restart.

## 5.4 Timeout and refund

Same broken quorum as 5.3 (XRPL EVM side), then one CIT sent by hand with a 2 minute timeout (`ibc tx ift send ... --timeout 2m`). Balance on XRPL EVM: 9.0 before, 8.0 after the send.

| UTC | Event |
| --- | --- |
| 15:59:27 | Packet 102 sent, timeout 2 min |
| 16:01:27 | Packet times out. The relayer is still stuck on `Checking send tx finality ... latest height quorum not met` |
| about 16:08 | Standalone attestor started again: the running relayer regains quorum and starts delivering the timeout |
| 16:09:04 | We restart the relayer to restore its config; the delivery in flight is cancelled (`context canceled`) |
| 16:10:09 | New process picks the packet up and submits the timeout on XRPL EVM (`kind=timeout`) |
| 16:10:12 | `Transfer complete ... status=COMPLETE_WITH_TIMEOUT`. Balance back to 9.0 |

What it tells us:

- The relayer first proves that the send is final on the source chain, and that needs the source chain's quorum. Without it, the relayer can neither deliver nor refund the packet. IFT burns the tokens on send and mints them back on timeout, so nothing is lost, but the sender cannot use them until the source attestors come back. Anyone using a route should know this.
- Once quorum returns, the refund happens without any manual step and without a restart.
- A relayer restart in the middle of a delivery loses nothing: the new process resumes from its database.

## Relayer start during the XRPL EVM snapshot

Found during 5.4. The relayer config was changed (and the relayer restarted) at 15:41 UTC, inside the snapshot window. The relayer would not start:

```
Error: creating evm client for chain "1449000": dialing websocket for chain 1449000:
  dialing rpc for chain 1449000: dial tcp 127.0.0.1:8543: connect: connection refused
```

The relayer needs a WebSocket to the XRPL EVM node at startup. The failover proxy (doc 15) only covers HTTP JSON-RPC, so with our node stopped the relayer exits. systemd restarted it every 10 s: 70 failed starts, about 12 minutes without the route v2 relayer, until the node came back at 15:54.

This only happens when the relayer **starts** inside the window (manual restart, crash, server reboot). A relayer already running when the node stops keeps working through the proxy, and the scheduled restart after the snapshot happens once the node is back.

For the prototype we keep it as an operating rule: no relayer restarts between :38 and :54 at 03 and 15 UTC. The exporter and the dashboard show the relayer unit as down if it happens anyway. For production: WebSocket failover as well, or a second node of our own.

## What we changed

**Quorum view in the exporter.** `scripts/ibcv2_exporter.py` now serves `/attestors.json` and these gauges:

- `ibcv2_attestor_state`: 1 ok, 2 error, 3 absent, 0 unknown
- `ibcv2_attestors_active` and `ibcv2_quorum_margin`, per chain
- `ibcv2_attestor_operations_total`

The exporter reads the configured attestors from the `attestors:` block of the relayer config (never the signers). The threshold comes from `QUORUM`. It compares both with the CLI's per-attestor counters, which restart with the relayer:

- **absent**: the chain had successful attestations since the relayer started and this attestor took part in none. That is the 5.3b case.
- **error**: its latest operations failed (5.1, 5.2).
- **unknown**: no traffic since the relayer started (the relayer only queries attestors when it moves a packet; the hourly canary guarantees some).

Cumulative totals are kept in a state file, so the counters do not go back to zero when the relayer restarts.

**Planned tests are not incidents.** A `planned.json` in the log directory lists time windows with a note:

```json
[{"start": 1796137200, "end": 1796141100, "note": "Prueba de fallo planificada (fase 5)"}]
```

Canary runs inside a window are published with `"planned": true` and the note. Failed planned runs do not open incidents or break streaks. `/canary.json` also returns `planned_7d`. The dashboard shows these runs in grey.

**XRPL EVM proxy binds first.** During the tests the relayer logged `connection refused` against the failover proxy (doc 15) right after the proxy was restarted. The proxy loaded its fallbacks from the endpoints API before opening its port, about 2 s. It now opens the port first and loads the fallbacks in the background. Until then, requests go to our own node.

## Alerts for production

| Signal | Source | Meaning |
| --- | --- | --- |
| `ibcv2_attestor_state == 3` (absent) | exporter | Relayer started without this attestor. Restart the relayer once the attestor answers |
| `ibcv2_quorum_margin == 0` | exporter | Working, but one more failure breaks quorum |
| `increase(attestor_operation_milliseconds_count{result="error"}[15m]) > 0` | relayer | An attestor fails to answer or sign |
| `increase(signer_operation_milliseconds_count{type="remote",result="error"}[15m]) > 0` | attestor | The KMS is not signing |
| `Skipping unresolvable configured attestor` in the relayer log | relayer | Same as absent, seen at startup |
| `quorum not met` in the relayer log | relayer | No quorum. Packets wait; if the source chain lost quorum, even timed out packets wait for it to come back |
| `ibcv2_service_up{service="...-relayer"} == 0` | exporter | Relayer down, for example started during the snapshot window |

## Open points

- The skip-at-startup behaviour belongs to the IBC CLI (lfdt-ibc/ibc at d364ce1). Ideally the relayer would keep retrying skipped attestors. Until then, the "absent" state in the exporter shows it.
- A small watchdog could restart the relayer once a skipped attestor answers again. Not built yet: the exporter alert covers the gap for now.
- WebSocket failover for XRPL EVM, so that a relayer can start while our node is down.
- A Zenith testnet reset cannot be tested on demand. The procedure is in doc 17.
