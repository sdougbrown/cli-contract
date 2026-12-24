import { defineApp } from "../dist/index.js";
import assert from "node:assert/strict";
const { document: doc, argv, signal } = JSON.parse(process.argv[2]);
function echo({ args, path, values, supplied }) {
  if (signal) {
    if (doc.handler_owned_signals)
      process.once(signal, () => (process.exitCode = 0));
    process.kill(process.pid, signal);
    return new Promise((resolve) => setImmediate(() => setImmediate(resolve)));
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
                cmd.output.mode === "json"
                  ? echo
                  : () => "fixture raw output\n",
            },
      ],
    ),
  );
}
const { schema, ...metadata } = doc;
const app = defineApp({ ...metadata, commands: build(doc.commands) });
assert.deepEqual(app.schemaDocument(), doc);
process.exitCode = await app.run(argv);
