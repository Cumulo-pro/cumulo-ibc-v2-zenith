# 4. Deploy the IBC stack

> **Historical: route v1 deployment** (pilot CLI, `finalityOffset: 1`). Route v2 was deployed with the current CLI and `finalityOffset: 0`: see [doc 12](12-route-v2-current-cli-kms.md).

```bash
DRY_RUN=1 ./scripts/03-deploy.sh   # plan only, no transactions
./scripts/03-deploy.sh 2>&1 | tee logs/deploy-$(date +%Y%m%d-%H%M).log
```

The script is idempotent: steps already done are reported as `skipped`, so it can be re-run after a partial failure.

## Steps

1. **Preflight:** both chains answer with the expected chain id; deployer and relayer hold the minimum gas.
2. **Register chains:** XRPL EVM with `--ws` (auto-relay source); Zenith without websocket.
3. **Core** on each chain: access manager, ICS26 router implementation and proxy.
4. **Attestation clients**, crossed, threshold 2:
   - on XRPL EVM, tracking Zenith, trusting `attestor-936485-1/2/3`
   - on Zenith, tracking XRPL EVM, trusting `attestor-1449000-1/2/3`
5. **GMP** on each chain.
6. **IFT** token CIT on each chain.
7. **Link** the two IFT tokens with `ift-bridge`.

The attestor set and threshold are fixed when the client is deployed. In this CLI version the dry run does not print them, so verify them after deployment:

```bash
IBC=~/ibc-zenith-poc/bin/ibc
$IBC --home ~/.ibc-zxrpl deploy show 1449000 2>&1 | grep -v sonic | jq '.clients[0].params'
$IBC --home ~/.ibc-zxrpl deploy show 936485  2>&1 | grep -v sonic | jq '.clients[0].params'
```

Contract addresses came out identical on both chains (deterministic deployment). See [results](10-results.md).

## Relayer configuration

```bash
./scripts/04-configure.sh
```

Renders the `chains`, `relayer` and `attestors` blocks from the deployment records, disables auto-relay on the Zenith end (clientB), merges them into `ibc.yml` (keeping `server`, `db` and `signers`, with a timestamped backup) and validates against both live chains with `config validate --live --strict`. Expected result: `"status": "valid"`.

`render-config` sets `finalityOffset: 1` for every attestor (marked TODO). Both chains have instant finality and support `finalized`; testing `0` is pending.

→ Next: [Relayer and Zenith watcher](05-relayer-and-watcher.md)
