# 10. Results, addresses and costs

> **Historical: route v1 results as of 26 Nov 2026.** Final results of both routes are in [doc 17](17-prototype-summary.md). Addresses and client ids are those of chain 936485, replaced in December 2026 ([doc 17](17-prototype-summary.md#zenith-testnet-migration-december-2026)).

## Contracts (same address on both chains)

| Contract | Address |
| --- | --- |
| ICS26 router | `0x538c3b21e406bC9FeADdf4a4F88DEa51f72d6188` |
| ICS26 router implementation | `0xf5DdD9532B70Ab1F4b0549Aa430d6EcDC3CdcEa1` |
| Access manager | `0xE50475eD041e5994f37f1E81991f30d117fBC1F0` |
| Attestation light client `link-1449000-936485` | `0x35D6CB3A15B79D13603FC5CEfF1dB27cc177201e` |
| GMP | `0xe29089d8aea04A2fA896A2664BFD93D741D19a0C` |
| IFT CIT (Cumulo Interchain Test) | `0x8e7F65f68EB006a611676F61Bd1F090465E30CB1` |

## Attestor sets

| Client on | Tracks | Attestors | Threshold |
| --- | --- | --- | --- |
| XRPL EVM | Zenith | `0x458F1fc472dCdBcb1212cB639599667517BA9E24`, `0xA0816414eF7Fb780CC5725DB55811E7421e0942C`, `0x1E7bE0A31bee94C613522dd7D004a2192940e9B7` | 2 |
| Zenith | XRPL EVM | `0x1EE307ff62C3C98965e5e02afa6F8C61FA822073`, `0xCF815e4c58b9943C412EDC7efD5ecF6cdE540ACf`, `0xb51148a603D47068534CAd60A9BD4dc61efF7705` | 2 |

## Transfers (26 November 2026, 10 CIT each)

| # | Direction | Relayed by | Send | Recv | Ack | Full cycle |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | XRPL EVM → Zenith | Websocket | `0x05c4d4f1…987a` | `0x2ee38c82…7782` | `0x0c7ad344…5762` | 53 s |
| 1 | Zenith → XRPL EVM | Manual relay | `0x6aba6e92…06ce` | `0x39ddae27…dfb9` | `0x390cecd3…5a24` | 83 s |
| 2 | XRPL EVM → Zenith | Websocket | `0x280a0842…3f75` | `0x64de101f…b048` | `0x351a3555…7ac0` | 63 s |
| 2 | Zenith → XRPL EVM | Watcher | `0x313e014b…6847` | `0x050a3192…9334` | `0x6be44c62…f906` | 76 s |
| 3 | XRPL EVM → Zenith | Websocket (systemd) | `0x6bf9ac65…c3c4` | `0xdd3563a2…a815` | `0xbf665d7f…91bb` | 70 s |
| 3 | Zenith → XRPL EVM | Watcher (systemd) | `0xcf2ee02e…ce74` | `0x619448b9…9e50` | `0xaefef2e8…4615` | 85 s |

For reference, the official Zenith IBC pilot reported 88 s (Zenith → Sepolia) and 71 s back, with a single attestor.

## Costs

| Item | XRPL EVM | Zenith |
| --- | --- | --- |
| Full deployment (core, client, GMP, IFT, link) | about 0.0142 XRP | about 0.0181 ZTH |
| Relayer, per transaction | about 0.0003 XRP | about 0.00045 ZTH |

With the Zenith faucet at 1 ZTH per day, ZTH is the operational bottleneck: 0.3 ZTH covers roughly 650 relayer transactions.

## Next steps planned on 26 Nov 2026, and what happened to them

| Planned step | Outcome |
| --- | --- |
| Run attestors as standalone processes on separate hosts | One attestor per chain moved to a separate provider ([doc 14](14-standalone-attestor.md)); the full move is part of the production design ([doc 17](17-prototype-summary.md)) |
| Documented failure tests | Done ([doc 16](16-failure-tests.md)). A Zenith reset cannot be triggered on demand; the procedure is in [doc 17](17-prototype-summary.md) |
| Test `finalityOffset: 0` | Done ([doc 12](12-route-v2-current-cli-kms.md)) |
| Current IBC CLI and a remote signer (Cosmos KMS) | Done ([doc 12](12-route-v2-current-cli-kms.md)) |
