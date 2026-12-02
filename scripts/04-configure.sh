#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Render relayer config, disable auto-relay on the Zenith end, merge, validate live.
# Same approach as cosmos/ibc-zenith-poc scripts/configure.sh.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

CFG="$IBC_HOME/ibc.yml"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cp "$CFG" "$CFG.bak.$(date +%s)"

say "Rendering relayer config"
ibc deploy render-config "$A" "$B" --signer-a relayer --signer-b relayer > "$TMP/rendered.yml"
grep -q "^chains:" "$TMP/rendered.yml" || die "render-config produced nothing usable"

# clientB is the Zenith end (B). No websocket there, so auto-relay must be off.
say "Disabling auto-relay on the Zenith end"
perl -0pi -e 's/(clientB:.*?autoRelay:\s*\n\s*enabled:\s*)true/${1}false/s' "$TMP/rendered.yml"
perl -0ne 'exit(/clientB:.*?enabled:\s*false/s ? 0 : 1)' "$TMP/rendered.yml" \
  && ok "clientB autoRelay disabled" || die "could not disable autoRelay, inspect $TMP/rendered.yml"

say "Merging into $CFG"
{ sed -n '1,/^chains:/p' "$CFG" | sed '$d'; cat "$TMP/rendered.yml"; sed -n '/^signers:/,$p' "$CFG"; } > "$TMP/merged.yml"
mv "$TMP/merged.yml" "$CFG"

# render-config drops relayer.chainOverrides. Zenith suggests a ~500 Gwei tip
# while accepting 1 Gwei, so cap it again (see docs/09-findings.md).
if ! grep -q 'chainOverrides' "$CFG"; then
  sed -i "/^relayer:$/a\\  chainOverrides:\\n    - chainId: \"$B\"\\n      evm:\\n        gasTipCapMultiplier: 0.002\\n        gasFeeCapMultiplier: 0.004" "$CFG"
  ok "gas multipliers set for chain $B"
fi

say "Validating against both live chains"
ibc config validate --live --strict
