# cli-contract

Declare a CLI once. Its command tree, argument parser and machine-readable
schema describe the same interface. [cli-registry](https://github.com/sdougbrown/cli-registry)
uses that schema to describe commands as typed tool calls.

## Installation

Choose a language and follow its quick start. You don't need to clone this repository.

| Quick start | Requirements | Install in your project |
| --- | --- | --- |
| [Go](GO.md#quick-start) | Go 1.26.8+ | `go get github.com/sdougbrown/cli-contract` |
| [Python](python/#quick-start) | Python 3.11+ | `python -m pip install cli-contract` |
| [TypeScript](typescript/#quick-start) | Node.js 22+ | `npm install cli-contract` |
| [Blood](blood/#quick-start) | Blood 0.0.22 and Clang 16+ | [Add the Git dependency and capabilities](blood/#installation), then run `blood pkg lock` |

To check an existing CLI written in any language, use the [Go checker](GO.md#check-a-cli):

```sh
go run github.com/sdougbrown/cli-contract/cmd/cli-contract@latest check ./mycli
```

## Shell completion

Generate a script once from any CLI that prints a v1 document. Pressing Tab
uses only shell builtins. Regenerate the script when the CLI changes.

```sh
go install github.com/sdougbrown/cli-contract/cmd/cli-contract@latest

# Bash (auto-loaded by bash-completion, or source from .bashrc)
mkdir -p ~/.local/share/bash-completion/completions
cli-contract completion bash mycli > ~/.local/share/bash-completion/completions/mycli

# Zsh (add fpath=(~/.local/share/zsh/site-functions $fpath) before compinit)
mkdir -p ~/.local/share/zsh/site-functions
cli-contract completion zsh mycli > ~/.local/share/zsh/site-functions/_mycli

# Fish
mkdir -p ~/.config/fish/completions
cli-contract completion fish mycli > ~/.config/fish/completions/mycli.fish
```

Use `--schema-command describe` if the CLI uses `describe` instead of `schema`.
For an interpreter command, pass the full invocation, for example
`cli-contract completion bash --name demo python demo.py`. Register the
result for a wrapper named `demo`, not for every Python program.
To generate without running the target, use
`cli-contract completion bash --schema-file doc.json --name mycli`.
The executable name defaults to the document's `name`.

If you manage agent CLIs with [botfiles](https://github.com/sdougbrown/botfiles),
a `[workstation]` `post_install` hook can regenerate completions for every
`cli-contract` tool into the same user directories on each `botfiles install`.

## Compatibility

The [v1 specification](spec/) defines observable behavior, not the parser,
handler API or help wording. Each SDK runs the [same cases](spec/index.json)
and validates its emitted document against the [schema](spec/cli-contract.schema.json).
We [release the SDKs independently](RELEASING.md) of the schema version.

## Development

Run these commands from the repository root. Each suite uses Go for the checker.
You only need the tools for the SDK you're working on.

| SDK | Setup | Test |
| --- | --- | --- |
| Go | Install Go 1.26.8 or newer. | `make test-go` |
| Python | Activate a virtual environment and run `python -m pip install './python[test]'`. | `make test-python` |
| TypeScript | Run `npm ci --prefix typescript`. | `make test-typescript` |
| Blood | Install Blood 0.0.22 and Clang 16 or newer. Make fetches the dependencies. | `make test-blood` |

Run `make test` for all suites or `make conformance` for shared cases only.
To check a local executable with the checkout's version of the checker:

```sh
go run ./cmd/cli-contract check ./mycli
```
