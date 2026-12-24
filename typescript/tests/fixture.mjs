import { defineApp } from "../dist/index.js";
import assert from "node:assert/strict";
const { document: doc, argv, signal } = JSON.parse(process.argv[2]);
function echo({ args, path, values, supplied }) {
  if (signal) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        throw Error(`missing ${signal}`);
      }, 10000);
      if (doc.handler_owned_signals)
        process.once(signal, () => {
          clearTimeout(timer);
          resolve({ received: signal });
        });
      process.kill(process.pid, signal);
    });
  }
  const select = (type) =>
    Object.fromEntries(
      Object.entries(values).filter(([, v]) => typeof v === type),
    );
  return {
    path,
    args,
    supplied,
    flags: select("string"),
    bools: select("boolean"),
    ints: select("number"),
  };
}
function build(commands) {
  return Object.fromEntries(
    Object.entries(commands).map(
      ([name, { use, url_positional, subcommands, ...cmd }]) => [
        name,
        subcommands
          ? { ...cmd, subcommands: build(subcommands) }
          : {
              ...cmd,
              handle:
                (cmd.output?.mode ?? "json") === "json"
                  ? echo
                  : () => "fixture raw output\n",
            },
      ],
    ),
  );
}
const { schema, signals, ...metadata } = doc;
const app = defineApp({ ...metadata, commands: build(doc.commands) });
const expected = { ...doc };
if (!doc.handler_owned_signals)
  expected.signals ??= { SIGINT: 130, SIGTERM: 143 };
for (const key of ["common_flags", "conditions"])
  if (!Object.keys(expected[key] ?? {}).length) delete expected[key];
assert.deepEqual(app.schemaDocument(), expected);
process.exitCode = await app.run(argv);
