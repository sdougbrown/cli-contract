# cli-contract for Python

## Installation

Use Python 3.11 or newer. In your virtual environment, install from [PyPI](https://pypi.org/project/cli-contract/):

```sh
python -m pip install cli-contract
```

For a uv project, run `uv add cli-contract` instead.

## Quick start

Save this as `demo.py`. The import name uses an underscore.

```python
from cli_contract import App, Command

app = App('demo', commands={
    'echo': Command(short='Echo words', positionals=[{'name': 'word', 'variadic': True}],
                    handle=lambda invocation: invocation.args),
})
raise SystemExit(app.run())
```

Run `python demo.py echo hello world` to print `["hello", "world"]`.
Run `python demo.py --help` to list commands.

## Usage

Without a subcommand, the default adapter reports a usage error (exit 2).
Set `bare_help=True` on `App` to print root help instead (exit 0). This choice
does not change the schema or explicit help requests.

Use v1 flag and rule dictionaries. `app.schema_document()` returns the derived
schema. Handlers receive `path`, `args`, `values` (including defaults) and
`supplied` (only explicit flags). Return a JSON value, a string for raw output,
or nothing for none. An optional `adapter(result, error)` returns a pair of
exit code and output value. Run on the main thread; set `handler_owned_signals`
to manage signals yourself.

## Development

From the repository root, run `python -m pip install './python[test]'` in a
virtual environment, then `make test-python`. Try `examples/python/demo schema`.
To build a wheel from the source archive, install `build` and run
`python -m build python`. Both artifacts go in `python/dist/`.
