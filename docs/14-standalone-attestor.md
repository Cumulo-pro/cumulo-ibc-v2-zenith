# 14. Standalone attestor on a separate provider

> **Current.** Route v2 attestation as it runs today.

Until now every attestor of route v2 ran inside the relayer process (`ibc relayer run`, "dual mode"). The 2-of-3 threshold was nominal: one host held enough keys to sign, and one host failure stopped everything. The CLI's production guidance asks for standalone attestors with one signer each.

This step moves one attestor per chain out of the relayer to a host on a second provider, and keeps the XRPL EVM attestor's key in Cosmos KMS on a signer host at a third provider. Relayer host, attestor host and signer host each run at a different provider:

```mermaid
flowchart LR
  subgraph A["Relayer host (provider 1)"]
    R["ibc relayer run<br/>+ 4 in-process attestors"]
  end
  subgraph B["Attestor host (provider 2)"]
    N["nginx :443<br/>TLS, relayer IP only"] --> T["ibc attestor run<br/>127.0.0.1:3102"]
  end
  subgraph C["Signer host (provider 3)"]
    K["Cosmos KMS<br/>gRPC + TLS, attestor host only"]
  end
  R -- "gRPC over TLS" --> N
  T -- "attestor-1449000-1: sign" --> K
```

| Attestor | Runs on | Key |
| --- | --- | --- |
| `attestor-1449000-1` (XRPL EVM) | attestor host | Cosmos KMS on the signer host |
| `attestor-936485-1` (Zenith) | attestor host | local file on the attestor host |
| the other four | relayer host, in-process | local files |

Zenith Testnet is now chain 936486. The attestor kept its original name, `attestor-936485-1`: names are free labels, and the chain comes from the attestor configuration.

The attestor keys did not change in this step, so their addresses did not change and the light clients were not touched.

## Why nginx in front

- The attestor's gRPC server has no TLS option (`server.listenAddr` only) and no caller authentication.
- The relayer can reach a remote attestor over TLS (`type: remote`, `grpc: https://…`).
- So the attestor listens on localhost and nginx terminates TLS with a public certificate (Let's Encrypt), forwards with `grpc_pass`, and allows only the relayer host. See `nginx/attestor-grpc.conf`.
- The relayer uses connect-go with the gRPC protocol over HTTP/2, which `grpc_pass` handles.

## Steps

1. Build the same CLI commit as the relayer (`d364ce1`) on the attestor host. Relayer and attestor must speak the same protocol version.
2. Create a system user (`ibcattest`, no shell, home `/var/lib/ibc-attestor`, mode 700).
3. Certificate with `certbot certonly --nginx -d <attestor-domain>`, then the nginx site.
4. Open the Cosmos KMS firewall to the attestor host.
5. Move the Zenith attestor key file to the attestor host (copy, check the address, then delete it on the relayer host with `shred -u`).
6. Attestor `ibc.yml`: the two chains (with their `ics26Router` and `ibcMulticall`), the two attestors with `finalityOffset: 0`, the remote KMS signer and the local signer. `server.listenAddr: 127.0.0.1:3102`, metrics on `127.0.0.1:18093`. Service: `systemd/ibc-attestor.service`.
7. On the relayer, replace both attestor entries with:

```yaml
- name: attestor-1449000-1
  type: remote
  grpc: https://<attestor-domain>
- name: attestor-936485-1
  type: remote
  grpc: https://<attestor-domain>
```

   then remove their signers from the relayer config and restart it. At startup the relayer asks each remote attestor for its chain and address. If one is unreachable it logs a warning and continues with the others.
8. Close the Cosmos KMS firewall to the relayer host: only the attestor host may ask for signatures now.

## Checks

- `ibc attestor info <name>` on the attestor host returns both addresses (the KMS one proves the path to the signer host).
- `--host` in the CLI query commands always dials plain `http://`; to test the TLS path from the relayer host use `curl --http2 -X POST -H 'content-type: application/grpc' https://<attestor-domain>/`: `404` means nginx let the call through, `403` means the source IP is not allowed.
- After a canary, `signer_operation_milliseconds_count` on the attestor host shows signatures for both attestors, and the relayer's own metrics no longer list them.

## Results

| | Value |
| --- | --- |
| Canary v2 after the move | OK, 27 s and 23 s per leg (unchanged) |
| Remote signature from the attestor host | 183 ms (237 ms from the relayer host) |
| Local signature on the attestor host | 0.06 ms |
| Attestor process | about 20 MB RAM at start, negligible CPU |

## What a host failure does now

| Host down | Effect |
| --- | --- |
| Attestor host | Each chain still has two in-process attestors: 2-of-3 holds, packets keep flowing |
| Signer host | Same: the KMS attestor stops, the other two sign |
| Relayer host | Relaying stops, but the standalone attestor keeps answering; another relayer could continue |

The relayer host still holds two of three keys per chain. Spreading those to separate hosts and providers is the full version of this step.
