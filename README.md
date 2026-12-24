# cli-contract

Declare a CLI once. Its command tree, argument parser and machine-readable
schema describe the same interface. [cli-registry](https://github.com/sdougbrown/cli-registry)
uses that schema to describe commands as typed tool calls.

## Implementations

- [Go](GO.md) — reference SDK and [black-box checker](GO.md#check-a-cli).
  Import `github.com/sdougbrown/cli-contract`. The module stays at the root
  so existing imports and `vX.Y.Z` tags keep working.

- [Python](python/) — install `./python[test]` in a virtual environment
  before running `make test-python`.

- [TypeScript](typescript/) — run `npm ci --prefix typescript` before
  `make test-typescript`.

- [Blood](blood/) — install Blood 0.0.22 and Clang 16 or newer, then run
  `make test-blood` from the repository root.

## Compatibility

The [v1 specification](spec/) defines observable behavior, not the parser,
handler API or help wording. Each SDK runs the [same cases](spec/index.json)
and validates its emitted document against the [schema](spec/cli-contract.schema.json).
Run `make test` for all suites or `make conformance` for shared cases only.
Run `make test-go` to work on Go alone.

[Release each SDK independently](RELEASING.md) of the schema version. Tag other SDKs as
`<language>/vX.Y.Z` and publish only the corresponding package. The checker
ships with Go and can test executables in any language:

```sh
go run ./cmd/cli-contract check ./mycli
```
