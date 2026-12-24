# cli-contract for TypeScript and Node.js

## Installation

Use Node.js 22 or newer. Install from [npm](https://www.npmjs.com/package/cli-contract):

```sh
npm install cli-contract
```

## Quick start

The package exports ES modules and includes TypeScript declarations. Save this
example as `demo.mjs` to run it directly with Node.js.

```ts
import { defineApp } from 'cli-contract';

const app = defineApp({
  name: 'demo',
  commands: {
    echo: {
      short: 'Echo words',
      positionals: [{ name: 'word', variadic: true }],
      handle: async inv => inv.args,
    },
  },
});
process.exitCode = await app.run();
```

Run `node demo.mjs echo hello world` to print `["hello","world"]`.
Run `node demo.mjs --help` to list commands.

## Usage

Use v1 names for flags and rules. `app.schemaDocument()` returns the derived
document. Handlers receive `path`, `args`, `values` (including defaults) and
`supplied` (only explicit flags). Return a JSON value, text for raw output or
nothing for none. `run(argv, adapter)` accepts a function mapping the result
and optional error to `{code, value}`. Integers must be safe JS integers.

Without a subcommand, the default adapter reports a usage error (exit 2).
Set `bareHelp: true` in `defineApp` to print root help instead (exit 0). This
choice does not change the schema or explicit help requests.

Node's default SIGINT and SIGTERM behavior applies. If you register your own
listeners, declare `handler_owned_signals: true`.

## Development

From the repository root, run `npm ci --prefix typescript`, then
`make test-typescript`. Try `examples/typescript/demo.mjs schema`.
Run `npm pack` in `typescript/` to build the package and its types.
