// SPDX-License-Identifier: Apache-2.0
//
// kms-evmaddr prints the EVM address of a secp256k1eth key file used by the
// Cosmos KMS gRPC signer, so the key never has to leave the signer host.
//
// Build inside a checkout of github.com/cosmos/kms (v0.1.0), which already
// provides both dependencies:
//
//   mkdir -p tools/evmaddr && cp main.go tools/evmaddr/
//   go build -mod=readonly -o kms-evmaddr ./tools/evmaddr
//
// Check it with Anvil's public test key 0 first:
//   echo ac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80 > /tmp/t.hex
//   ./kms-evmaddr /tmp/t.hex   # 0xf39fd6e51aad88f6f4ce6ab8827279cfffb92266
package main

import (
	"encoding/hex"
	"fmt"
	"os"

	"github.com/cosmos/kms/signing/file"
	"golang.org/x/crypto/sha3"
)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: kms-evmaddr <key-file>")
		os.Exit(2)
	}
	s, err := file.LoadSecp256k1Eth(os.Args[1])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	pub := s.PubKeyUncompressed()
	h := sha3.NewLegacyKeccak256()
	h.Write(pub[1:])
	fmt.Println("0x" + hex.EncodeToString(h.Sum(nil)[12:]))
}
