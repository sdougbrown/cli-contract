# cli-contract for Blood

## Installation

Blood fetches the SDK directly from Git. No registry download is required.
Use Blood 0.0.22 and Clang 16 or newer. Start a standalone project:

```sh
blood new demo
cd demo
```

Replace `package.blood` with this manifest. In an existing package, add the
dependency and grant to your existing lists. In a workspace, put `grants` in
`workspace.blood` instead.

```blood
Package {
    name: "demo"
    entry: "demo.main"
    deps: [Dep {
        name: "cli_contract"
        source: .Git {
            url: "https://github.com/sdougbrown/cli-contract.git"
            rev: "3956930da491917f19ed07145b845b3f4d1de568"
            path: "blood"
        }
        caps: [.Random, .Stdio]
    }]
    grants: [Grant { via: ["cli_contract", "umpire"], caps: [.Random] }]
}
```

Run `blood pkg lock` and commit `package.lock`. On a fresh checkout, run
`blood pkg fetch`. The SDK and Umpire need `.Random` for secure maps.
`Output.write()` needs `.Stdio`. `std.sys.Host` provides both.

## Quick start

Replace `main.blood` with:

```blood
namespace demo

pub fn main() -> u8 needs { std.sys.Host } fails { std.sys.IoError, cli_contract.Error } {
    let app = cli_contract.App.from_json(r#"{
        "name":"demo",
        "commands":{"echo":{"short":"Echo a word","positionals":[{"name":"WORD","required":true}]}}
    }"#)?
    let out = app.run(std.os.args()) { inv =>
        cli_contract.Output.json(.Str { value: inv.args[0].clone() })
    }
    out.write()?
}
```

Run `blood run -- echo hello` to print `"hello"`. Run `blood run -- --help`
to list commands. The binary needs neither Go nor a schema file at runtime.

## Usage

Pass `App.new` a `std.json.Value`, or use `App.from_json` for a string.
Use the [v1 document](../spec/) field names. The SDK derives `schema`, `use`,
`url_positional` and the library-owned signal codes.

`run` takes argv without the executable name. Dispatch on `inv.path` in the
handler. `inv.args` contains positionals, `inv.values` includes defaults, and
`inv.supplied` contains only explicit flags. The SDK evaluates input rules
against supplied values before applying defaults. `app.schema_document()`
returns the document as a JSON value.

Return `Output.json(value)` for a JSON success. For raw output, silence or
application errors, return an `Output` with `code`, `stdout` and `stderr`
matching the declared `inv.mode`. `write()` sends the streams to Stdio and
returns the exit code. The SDK routes usage errors to exit 2. Set
`app.bare_help = true` to print help instead when no command is supplied.

Leave POSIX signal handling at its defaults for SIGINT and SIGTERM. If the
application installs its own handlers, declare `handler_owned_signals: true`.

## Development

From the repository root, run `make test-blood`, then `./examples/blood/demo schema`
to inspect the [demo](../examples/blood/main.blood). In tests, use
`provide { std.sys.Random.Fixed }` for deterministic randomness.

`make conformance-blood` compiles a [fixture executable](fixture/main.blood).
The Go test harness loads the shared index, validates Blood's emitted documents,
and checks process exit codes and both streams. Only the fixture executable
uses C signal functions. `make test-blood` also runs native tests, checks and
lint, then runs the black-box checker against the demo.
