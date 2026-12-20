# 12. Route v2: current CLI, finality offset 0 and Cosmos KMS

> **Historical: route v2, initial stage (27 Nov 2026).** How route v2 was built: current CLI, `finalityOffset: 0`, Cosmos KMS. At this stage all six attestors ran inside the relayer process and route v1 still ran alongside. The current architecture adds the standalone attestor ([doc 14](14-standalone-attestor.md)) and the XRPL EVM failover proxy ([doc 15](15-xrpl-failover-proxy.md)); route v1 was retired on 2 Dec 2026 ([doc 17](17-prototype-summary.md)). Addresses and client ids are those of chain 936485, replaced in December 2026 ([doc 17](17-prototype-summary.md#zenith-testnet-migration-december-2026)).

Route v1 (docs 1 to 11) runs the CLI from the original PoC commit. Route v2 is a second, independent XRPL EVM Testnet ↔ Zenith Testnet route that follows the production guidance of the IBC CLI as closely as a lab allows:

- the current CLI from LF Decentralized Trust, unmodified, with its own metrics
- attestors that sign the latest final block (`finalityOffset: 0`)
- one attestor whose key lives in Cosmos KMS on a separate host, provider and region

Both routes run side by side on the same relayer host. Route v1 keeps running unchanged as the reference.

## Architecture

```mermaid
flowchart LR
  subgraph relayer_host["Relayer host"]
    R2["ibc relayer run<br/>(route v2, 6 attestors in-process)"]
    W2["watcher v2"]
    P["Zenith fee proxy<br/>127.0.0.1:18547"]
    X["XRPL EVM node"]
  end
  subgraph signer_host["Signer host (other provider, other region)"]
    K["Cosmos KMS v0.1.0<br/>gRPC SignerService"]
  end
  R2 -- "gRPC + TLS (own CA)<br/>firewall: relayer host only" --> K
  R2 -- "JSON-RPC + WS" --> X
  R2 -- "JSON-RPC" --> P
  W2 --> P
  P -- "all calls unchanged,<br/>tip answered locally" --> Z["Zenith RPC"]
```

| | Route v1 | Route v2 |
| --- | --- | --- |
| IBC CLI | PoC commit `21e534c` (cosmos/ibc, `link/`) | `lfdt-ibc/ibc` `d364ce1`, unmodified |
| Client ID | `link-1449000-936485` | `cli-1449000-936485` |
| Attestors | 2-of-3 per chain, local keys | 2-of-3 per chain, one XRPL EVM attestor signs through Cosmos KMS |
| Finality offset | 1 | 0 |
| Config home | `~/.ibc-zxrpl` | `~/.ibc-zxrpl-v2` |
| Relayer wallet | `relayer` | `relayer-v2` (never share a relayer key between relayers) |
| Watcher state | `logs/` | `logs-v2/` (never share state files between watchers) |
| Canary | minute 17 | minute 47 |
| Public metrics | `/metrics`, `/canary.json` | `/v2/metrics`, `/v2/canary.json` |

## 1. Build the current CLI

Build it next to the PoC binary, never over it.

```bash
mkdir -p ~/ibc-current && cd ~/ibc-current
git clone --depth 1 https://github.com/lfdt-ibc/ibc.git src
cd src/cli && make build          # Go 1.26.11 or later
./bin/ibc --help
```

## 2. Check that `finalityOffset: 0` is possible

With offset 0 the attestor signs up to the block the RPC reports as `finalized`. Both chains must answer that tag:

```bash
for rpc in http://127.0.0.1:8542 https://rpc.testnet.zenith.network; do
  for tag in latest finalized; do
    curl -s -X POST -H 'Content-Type: application/json' \
      --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_getBlockByNumber\",\"params\":[\"$tag\",false]}" "$rpc" \
      | jq -r --arg t "$tag" '"\($t) \(.result.number)"'
  done
done
```

On both testnets `finalized` equals `latest`. XRPL EVM has instant finality (CometBFT). For Zenith this is what its RPC reports; we also checked that recent Zenith blocks never change hash or content after they appear.

## 3. Cosmos KMS on the signer host

The current CLI ships a `remote` signer type that talks to the Cosmos KMS `SignerService` over gRPC. The CLI pins Cosmos KMS **v0.1.0**; use exactly that version.

```bash
# Go in its own folder, so nothing else on the host changes
sudo apt-get install -y build-essential git
GOV=$(curl -s 'https://go.dev/VERSION?m=text' | head -1)
curl -fsSLO "https://go.dev/dl/${GOV}.linux-amd64.tar.gz"
sudo mkdir -p /opt/go-kms && sudo tar -C /opt/go-kms --strip-components=1 -xzf "${GOV}.linux-amd64.tar.gz"

git clone --depth 1 --branch v0.1.0 https://github.com/cosmos/kms.git ~/src/kms
cd ~/src/kms && PATH=/opt/go-kms/bin:$PATH make build
sudo install -m 755 build/kms /usr/local/bin/cosmos-kms

sudo useradd --system --home-dir /var/lib/cosmos-kms --create-home --shell /usr/sbin/nologin cosmoskms
sudo chmod 700 /var/lib/cosmos-kms
```

TLS with an own CA, and a new attestor key (hex, 32 bytes). Never reuse an attestor key from another client.

```bash
sudo -u cosmoskms bash -c '
umask 077; mkdir -p /var/lib/cosmos-kms/tls /var/lib/cosmos-kms/keys; cd /var/lib/cosmos-kms/tls
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 365 \
  -keyout ca.key -out ca.crt -subj "/CN=attestor signer CA"
openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout server.key -out server.csr -subj "/CN=attestor-signer"
printf "subjectAltName=IP:<signer-host-ip>\nextendedKeyUsage=serverAuth\n" > ext.cnf
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -out server.crt -extfile ext.cnf
rm server.csr ext.cnf
openssl rand -hex 32 > /var/lib/cosmos-kms/keys/attestor-1449000-1.hex'
```

`kms.yaml` with **only** a `grpc` block. Without `chains` or `validators` it never speaks privval, so it cannot touch consensus signing on a host that also runs validator tooling. `algorithm: secp256k1eth` is required; the default is ed25519.

```yaml
grpc:
  listen: <signer-host-ip>:9443
  tls_cert: /var/lib/cosmos-kms/tls/server.crt
  tls_key: /var/lib/cosmos-kms/tls/server.key
  keys:
    - id: attestor-1449000-1
      backend: file
      algorithm: secp256k1eth
      key_file: /var/lib/cosmos-kms/keys/attestor-1449000-1.hex
```

The gRPC service does not authenticate callers and cannot require client certificates, so access is restricted by network: the firewall opens port 9443 to the relayer host only. The service runs under systemd with `MemoryMax=128M`, `CPUQuota=30%`, `OOMScoreAdjust=500` and the usual sandboxing (`ProtectSystem=strict`, `NoNewPrivileges`, `PrivateTmp`). It uses about 8 MB of RAM.

### The attestor address

The CLI cannot derive an EVM address for a remote signer (`cannot derive an address for remote signer`), but the light client needs it. Derive it on the signer host, so the key never leaves it, with the small helper in [`tools/kms-evmaddr`](../tools/kms-evmaddr/main.go), built against the Cosmos KMS module: it loads the key file with `file.LoadSecp256k1Eth` and prints `keccak256(pubkey)[12:]`. Check the helper first with a public test key (Anvil account 0 must give `0xf39f…2266`).

### Verify from the relayer host

```bash
openssl s_client -connect <signer-host-ip>:9443 -CAfile ~/.ibc-kms/ca.crt -alpn h2 </dev/null 2>/dev/null \
  | grep -E "Verify return code|ALPN"      # expect "0 (ok)" and "h2"
```

## 4. Zenith fee proxy

The current CLI no longer has `gasTipCapMultiplier` / `gasFeeCapMultiplier`. It always uses the tip the node suggests, about 500 Gwei on Zenith, while the base fee is a few wei and Zenith accepts 1 Gwei. `scripts/zenith-fee-proxy.py` (standard library, localhost only) forwards every JSON-RPC call unchanged and answers `eth_maxPriorityFeePerGas` with 1 Gwei. Point the Zenith chain of route v2 at it (`http://127.0.0.1:18547`). Service: `systemd/ibc-zxrpl-zenith-proxy.service`.

The core stack on Zenith cost 0.0092 ZTH through the proxy, against an estimated 4.6 ZTH at the suggested tip.

## 5. Configuration

`ibc config new`, copy the deployer key, create new attestor keys with `keys new ecdsa <name> --populate-config`, then complete `ibc.yml`. The relevant parts:

```yaml
server:
  listenAddr: 127.0.0.1:3101          # route v1 uses 3100
observability:
  metrics: true
  type: simple
  simpleMetricsListenAddr: 127.0.0.1:18091   # default is 0.0.0.0:9090
chains:
- chainId: "1449000"
  evm: { rpc: http://127.0.0.1:8542, ws: ws://127.0.0.1:8543 }
  deployer: deployer
- chainId: "936485"
  evm: { rpc: http://127.0.0.1:18547 }       # fee proxy; Zenith has no public WebSocket
  deployer: deployer
attestors:
- { name: attestor-1449000-1, chainId: "1449000", type: local, signer: kms-attestor-1449000-1, finalityOffset: 0 }
- { name: attestor-1449000-2, chainId: "1449000", type: local, signer: attestor-1449000-2, finalityOffset: 0 }
# ... four more, all with finalityOffset: 0
signers:
- alias: kms-attestor-1449000-1
  type: remote
  grpc: https://<signer-host-ip>:9443
  remoteKeyId: attestor-1449000-1
  tls: { caFile: /home/ibcv2/.ibc-kms/ca.crt }
```

Before deploying anything, prove the remote signer works. Start `ibc attestor run` and ask the KMS attestor for its address and a state attestation:

```bash
ibc --home ~/.ibc-zxrpl-v2 attestor info attestor-1449000-1           # address from KMS
ibc --home ~/.ibc-zxrpl-v2 attestor state-attestation attestor-1449000-1 --height <h>
```

`attestor run` needs `ics26Router` in every chain, so this check comes after `deploy core`.

## 6. Deploy

```bash
ibc deploy core --chain 1449000 --populate-config --yes
ibc deploy core --chain 936485  --populate-config --yes

# client on Zenith that tracks XRPL EVM: pass the KMS attestor by address
ibc deploy client attestation --chain 936485 --counterparty-chain 1449000 \
  --attestors <kms-attestor-address>,<attestor-1449000-2>,<attestor-1449000-3> --threshold 2 --yes
ibc deploy client attestation --chain 1449000 --counterparty-chain 936485 \
  --attestors attestor-936485-1,attestor-936485-2,attestor-936485-3 --threshold 2 --yes

ibc deploy gmp --chain 1449000 --yes; ibc deploy gmp --chain 936485 --yes
ibc deploy ift --name "Cumulo Interchain Test" --symbol CIT --rate-limit-capacity 1000000000000000000000 --chain <id> --yes
ibc deploy ift-bridge --chain-a 1449000 --ift-a <cit-a> --chain-b 936485 --ift-b <cit-b> --yes
ibc deploy render-config 1449000 936485 --signer-a relayer-v2 --signer-b relayer-v2 --populate-config --yes
```

After `render-config`, fix two things by hand (see findings):

1. remove the attestor it appends for the KMS address, with an empty `signer` and `finalityOffset: 1`
2. set `autoRelay.enabled: false` on the Zenith end; the CLI requires a WebSocket for auto-relay

Then `ibc config validate --live`.

## 7. Services

| Unit | Role |
| --- | --- |
| `ibc-zxrpl-zenith-proxy` | 1 Gwei tip for Zenith |
| `ibc-zxrpl-v2-relayer` | relayer and in-process attestors |
| `ibc-zxrpl-v2-watcher` | relays Zenith sends by tx hash; `LOG_DIR=logs-v2`, `RELAYER_KEY=relayer-v2`, `CONF=0`, `LOOKBACK=30` |
| `ibc-zxrpl-v2-canary.timer` | hourly round trip at minute 47 |
| `ibc-zxrpl-v2-exporter` | second exporter instance on `127.0.0.1:18092`, with `CLI_METRICS` re-exporting signer, attestation and event stream metrics from the CLI |

## Results

| | Route v1 | Route v2 |
| --- | --- | --- |
| XRPL EVM → Zenith | 65 to 118 s | 19 to 28 s |
| Zenith → XRPL EVM | 70 to 97 s | 24 to 33 s |
| Signature, local key | | 0.17 ms |
| Signature, Cosmos KMS on another continent | | 237 ms (network round trip about 230 ms) |
| Relayer process with 6 attestors | 66 MB RAM | 65 MB RAM, about 0.2 % of one core |

The remote signature adds about a quarter of a second to legs that take 20 to 30 seconds. The gain from `finalityOffset: 0` is much larger than the cost of remote signing.

## Findings

1. **No gas tip option in the current CLI.** `chainOverrides` keeps only timing, batching and retries. On chains whose node suggests an outsized tip, a local proxy is the cleanest fix that keeps the CLI unmodified.
2. **Remote signers have no address in the CLI.** Pass the address to `deploy client attestation --attestors` and derive it on the signer host.
3. **`render-config` duplicates remote-signer attestors**, with an empty signer and `finalityOffset: 1`. Remove the duplicate before `config validate`.
4. **Auto-relay requires a WebSocket at startup.** For a chain without one, keep auto-relay off on that end and use a watcher. The CLI's own clearing pass only runs on ends with auto-relay.
5. **Zenith blocks are produced on demand.** With `finalityOffset` above 0, a send can wait for the next block, which depends on other users' activity. With offset 0 there is no such wait.
6. **Cosmos KMS gRPC has no caller authentication.** Restrict it by network and keep TLS on. The README documents only `file` keys for gRPC; the v0.1.0 code also accepts `pkcs11` and `awskms`.

The next stage moved one attestor per chain out of the relayer process to a standalone host (`ibc attestor run` behind TLS), so that the relayer, the attestor and the signer run on three different providers: see [doc 14](14-standalone-attestor.md).
