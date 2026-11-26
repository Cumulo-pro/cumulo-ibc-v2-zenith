# 9. Findings and troubleshooting

## `incorrect chain-id; expected 262144, got 1449000`

Every EVM transaction to the XRPL EVM node was rejected. The node validated EVM transactions with `evm-chain-id = 262144`, the Cosmos EVM default, while `eth_chainId` answered 1449000. Queries worked; only signed EVM transactions failed. Cosmos bank sends were not affected.

Fix in the node's `app.toml`, then restart:

```toml
[evm]
evm-chain-id = 1449000   # 1440000 on mainnet
```

Check it with a 0-value transaction (`cast send <own-address> --value 0 ...`). If `cast` reports that waiting for the receipt failed, query it with `cast receipt`: it was a client timeout.

## Faucet API refused

`This request didn't come from the faucet page, so it was refused.` The Zenith faucet no longer accepts API calls. Use the page with GitHub sign-in (1 ZTH per account per 24 h) and split funds with `cast send`.

## Commit not found when building the CLI

`fatal: reference is not a tree: 21e534c…`. The PoC commit is in `cosmos/ibc`, not in `lfdt-ibc/ibc`, and its CLI lives in `link/`. Use `ibc-zenith-poc/scripts/build-ibc.sh`.

## Errors hidden by `tail`

The CLI prints its usage text after an error, and `tail` in the scripts keeps only the usage. Re-run the failing step without `tail` to see the error line.

## Exporter shows `ibcv2_chain_up{chain="zenith-testnet"} 0`

The Zenith RPC rejected Python's default User-Agent. The exporter now sends `cumulo-ibcv2-exporter/0.1`.

## Minor notes

- `sudo -iu ibcv2` opens a new shell: commands pasted after it in the same block are lost. Paste them once inside.
- The CLI server defaults to `0.0.0.0:3000`; `01-keys.sh` binds it to `127.0.0.1:3100`.
- `WARNING: sonic/ast ... fallback to encoding/json` is harmless.
- Gas on Zenith was about 1 Gwei (the PoC mentioned 7 wei). Still cheap.

→ Next: [Results, addresses and costs](10-results.md)
