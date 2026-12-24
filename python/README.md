# cli-contract for Python

From the repository root run `python -m pip install './python[test]'` in a
virtual environment, then `make test-python`. Run `examples/python/demo --help`.

To test the release artifacts, install `build` and run `python -m build python`.
This creates a source archive in `python/dist/` and builds the wheel from that
archive, without relying on the rest of the checkout.

```python
from cli_contract import App, Command

app = App('demo', commands={
    'echo': Command(short='Echo words', positionals=[{'name': 'word', 'variadic': True}],
                    handle=lambda invocation: invocation.args),
})
raise SystemExit(app.run())
```

Without a subcommand, the default adapter reports a usage error (exit 2).
Set `bare_help=True` on `App` to print root help instead (exit 0). This choice
does not change the schema or explicit help requests.

Use v1 flag and rule dictionaries. `app.schema_document()` returns the derived
schema. Handlers receive `path`, `args`, `values` (including defaults) and
`supplied` (only explicit flags). Return a JSON value, a string for raw output,
or nothing for none. An optional `adapter(result, error)` returns a pair of
exit code and output value. Run on the main thread; set `handler_owned_signals`
to manage signals yourself.
