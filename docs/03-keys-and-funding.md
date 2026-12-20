# 3. Keys and funding

> **Reference.** Applies to both routes. Route v2 adds remote signing with Cosmos KMS: see [doc 12](12-route-v2-current-cli-kms.md).

## Keys

```bash
cd ~/cumulo-zxrpl
./scripts/01-keys.sh
```

Creates, in `~/.ibc-zxrpl`:

| Key | Use | Needs gas |
| --- | --- | --- |
| `deployer` | Deploys contracts, owns the IFT token | Both chains |
| `relayer` | Submits recv, ack and timeout transactions | Both chains |
| `attestor-1449000-1/2/3` | Watch XRPL EVM, sign for the client on Zenith | No |
| `attestor-936486-1/2/3` | Watch Zenith, sign for the client on XRPL EVM | No |

`--populate-config` only adds the keys to the `signers` block. The `attestors` block (which chain each attestor watches) is generated later by `render-config` from the deployed clients, so the key names are free. Our own route still uses the names `attestor-936485-1/2/3`, from before Zenith Testnet changed its chain id ([doc 17](17-prototype-summary.md#zenith-testnet-migration-december-2026)).

The script also binds the CLI server to `127.0.0.1:3100` (the default is `0.0.0.0:3000`) and sets the keystore to mode 700.

## Funding

```bash
./scripts/02-fund.sh   # shows balances and what is missing
```

**Zenith (ZTH):** the faucet at `https://explorer.zenith.network/faucet` requires GitHub sign-in and gives 1 ZTH per GitHub account every 24 hours. The API used by the PoC no longer accepts requests from outside the page. 1 ZTH is enough for many deployments, so split it from the deployer to the relayer:

```bash
IBC=~/ibc-zenith-poc/bin/ibc
PK=$($IBC --home ~/.ibc-zxrpl keys show deployer --private 2>/dev/null | grep -v sonic | jq -r '.privateKey')
cast send <relayer-address> --value 0.3ether --private-key "$PK" --rpc-url https://rpc.testnet.zenith.network
unset PK
```

(`0.3ether` means 0.3 of the native token.) The private key is held only in a shell variable and never printed.

**XRPL EVM (XRP):** use the XRPL EVM testnet faucet, or a bank send from a funded testnet key. Cosmos bank sends need the `ethm1` form of the address (`exrpd debug addr <hex-without-0x>`) and chain id `xrplevm_1449000-1`.

Minimums in `env.sh`: 0.1 ZTH and 1 XRP per account.

→ Next: [Deploy the IBC stack](04-deploy.md)
