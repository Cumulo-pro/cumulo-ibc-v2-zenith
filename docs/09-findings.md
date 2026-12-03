# 9. Findings and troubleshooting

## Faucet API refused

`This request didn't come from the faucet page, so it was refused.` The Zenith faucet no longer accepts API calls. Use the page with GitHub sign-in (1 ZTH per account per 24 h) and split funds with `cast send`.

## Commit not found when building the CLI

`fatal: reference is not a tree: 21e534c…`. The PoC commit is in `cosmos/ibc`, not in `lfdt-ibc/ibc`, and its CLI lives in `link/`. Use `ibc-zenith-poc/scripts/build-ibc.sh`.

## Errors hidden by `tail`

The CLI prints its usage text after an error, and `tail` in the scripts keeps only the usage. Re-run the failing step without `tail` to see the error line.

## Exporter shows `ibcv2_chain_up{chain="zenith-testnet"} 0`

The Zenith RPC rejected Python's default User-Agent. The exporter now sends `cumulo-ibcv2-exporter/0.1`.

## Relayer websocket subscription dropped silently

After about four idle hours, an XRPL EVM → Zenith send emitted its `SendPacket` event but the relayer never registered it (`relayer packets` returned no packets) and logged no error. The hourly canary caught it; a manual `ibc relayer relay --chain-id 1449000 --tx-hash <tx>` delivered it with about 5 minutes left before the timeout. Nginx was not the cause (its websocket timeout was already 24 h). Mitigations: the relayer now uses the node's local websocket, and the watcher relays any XRPL EVM send the relayer has not picked up after 30 s.

## Zenith suggests a 500 Gwei priority fee

`eth_gasPrice` on Zenith returned about 500 Gwei while the base fee was 7 wei. The relayer takes the suggested tip, so one recv transaction cost up to 0.18 ZTH and, once the balance fell below the worst case (`gas limit × fee cap`), delivery failed with `insufficient funds for gas * price + value`. Zenith accepts a 1 Gwei tip. The relayer computes `tip = suggested` and `fee cap = tip + 2 × base fee`, then applies per-chain multipliers, so add under `relayer:` in `ibc.yml`:

```yaml
  chainOverrides:
    - chainId: "936485"
      evm:
        gasTipCapMultiplier: 0.002   # 500 Gwei suggested -> 1 Gwei
        gasFeeCapMultiplier: 0.004   # fee cap about 2 Gwei
```

After that, relayer transactions on Zenith cost about 0.0003 ZTH. If Zenith later suggests normal prices again, these multipliers would make the tip very small; the hourly canary would show it.

`render-config` (script 04) rewrites the `relayer` block, so re-add `chainOverrides` after running it.

## Minor notes

- `sudo -iu ibcv2` opens a new shell: commands pasted after it in the same block are lost. Paste them once inside.
- The CLI server defaults to `0.0.0.0:3000`; `01-keys.sh` binds it to `127.0.0.1:3100`.
- `WARNING: sonic/ast ... fallback to encoding/json` is harmless.
- Gas on Zenith was about 1 Gwei (the PoC mentioned 7 wei). Still cheap.

→ Next: [Results, addresses and costs](10-results.md)
