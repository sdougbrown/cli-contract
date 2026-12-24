# cli-contract for Blood

Use Blood 0.0.22 and Clang 16 or newer. From the repository root:

```sh
make test-blood
./examples/blood/demo echo hello
./examples/blood/demo schema
```

The [demo](../examples/blood/main.blood) imports `cli_contract` from the
workspace. Its binary needs neither Go nor a schema file at runtime.
`blood pkg fetch` restores the locked Umpire runtime and its regex dependency.
Grant `cli_contract` `.Random` for the secure maps used by the SDK and Umpire,
and `.Stdio` if you call `Output.write()`. `std.sys.Host` provides both.
In tests, `provide { std.sys.Random.Fixed }` supplies deterministic randomness.

## Declare and run

Pass `App.new` a `std.json.Value`, or use `App.from_json` for a string.
Use the [v1 document](../spec/) field names. The SDK derives `schema`, `use`,
`url_positional` and the library-owned signal codes.

```blood
let app = cli_contract.App.from_json(r#"{
    "name":"demo",
    "commands":{"echo":{"short":"Echo a word","positionals":[{"name":"WORD","required":true}]}}
}"#)?
let out = app.run(std.os.args()) { inv =>
    cli_contract.Output.json(.Str { value: inv.args[0].clone() })
}
out.write()?
```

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

## Conformance

`make conformance-blood` compiles a [fixture executable](fixture/main.blood).
The Go test harness loads the shared index, validates Blood's emitted documents,
and checks process exit codes and both streams. Only the fixture executable
uses C signal functions. `make test-blood` also runs native tests, checks and
lint, then runs the black-box checker against the demo.
