# cli-contract for Python

From the repository root run `python -m pip install './python[test]'` in a
virtual environment, then `make test-python`. Build the wheel from the checkout
with `pip wheel --no-deps ./python`. Run `examples/python/demo --help`.

```python
from cli_contract import App, Command

app = App('demo', commands={
    'echo': Command(short='Echo words', positionals=[{'name': 'word', 'variadic': True}],
                    handle=lambda invocation: invocation.args),
})
raise SystemExit(app.run())
```

Use v1 flag and rule dictionaries. `app.schema_document()` returns the derived
schema. Handlers receive `path`, `args`, `values` (including defaults) and
`supplied` (only explicit flags). Return a JSON value, a string for raw output,
or nothing for none. An optional `adapter(result, error)` returns a pair of
exit code and output value. Run on the main thread; set `handler_owned_signals`
to manage signals yourself.
