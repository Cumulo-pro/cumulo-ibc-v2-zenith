# 2. Prerequisites

> **Reference.** Applies to both routes. The CLI build below is the pilot CLI used by route v1; route v2 builds the current CLI as described in [doc 12](12-route-v2-current-cli-kms.md).

## Host

A small VPS is enough: no chain node runs on it. Reference: 2 to 4 vCPU, 4 to 8 GB RAM (compilation is the peak), 40 GB SSD. Use a dedicated host or at least a dedicated user, because it holds the deployer, relayer and attestor keys.

```bash
sudo adduser --disabled-password --gecos "" ibcv2
sudo -iu ibcv2
```

Everything below runs as `ibcv2` unless it says otherwise. `ibcv2` has no sudo: system changes (systemd, nginx) are done from an admin user.

## Tools

| Tool | Version | Notes |
| --- | --- | --- |
| Go | 1.26 or newer (1.26.11 or newer for the current CLI of route v2) | The PoC build script sets `GOTOOLCHAIN=auto`, so an older Go fetches the right toolchain |
| git, jq, curl, python3 | any recent | |
| Foundry (`cast`) | latest | `curl -L https://foundry.paradigm.xyz \| bash && foundryup` |

## RPC endpoints

| Chain | JSON-RPC | Websocket |
| --- | --- | --- |
| XRPL EVM Testnet (1449000) | `https://json-rpc.xrpl.cumulo.com.es` | `wss://ws.xrpl.cumulo.com.es` |
| Zenith Testnet (936485) | `https://rpc.testnet.zenith.network` | none |

Check chain ids and the `finalized` block tag:

```bash
for RPC in https://rpc.testnet.zenith.network https://json-rpc.xrpl.cumulo.com.es; do
  curl -s -X POST $RPC -H 'content-type: application/json' \
    --data '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}'; echo
  curl -s -X POST $RPC -H 'content-type: application/json' \
    --data '{"jsonrpc":"2.0","id":2,"method":"eth_getBlockByNumber","params":["finalized",false]}' | head -c 120; echo
done
```

Expected: `0xe4a25` for Zenith and `0x161c28` for XRPL EVM, and a block for `finalized` on both.

If you run your own XRPL EVM node, check `evm-chain-id` in `app.toml` (see [findings](09-findings.md)).

## IBC CLI at the PoC commit

The scripts use the CLI commit that `cosmos/ibc-zenith-poc` was verified against (`21e534c`). That commit lives in `cosmos/ibc` (not in the newer `lfdt-ibc/ibc`) and builds from `link/`. The PoC build script handles it:

```bash
cd ~ && git clone https://github.com/cosmos/ibc-zenith-poc.git
cd ibc-zenith-poc && bash scripts/build-ibc.sh
go version -m bin/ibc | grep vcs.revision   # 21e534cfe98eaebeebb41d8907ede2adb7fd90af
```

This version has no `--version` flag and no built-in metrics.

## This repository

Clone it as `~/cumulo-zxrpl` (the systemd units use that path):

```bash
git clone https://github.com/Cumulo-pro/cumulo-ibc-v2-zenith.git ~/cumulo-zxrpl
```

Ports used on the host (all local): 3100 relayer HTTP, 18090 exporter.

→ Next: [Keys and funding](03-keys-and-funding.md)
