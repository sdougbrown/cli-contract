#!/usr/bin/env node
import { defineApp } from "../../typescript/dist/index.js";
const app = defineApp({
  name: "demo",
  version: "1.0",
  commands: {
    schema: { short: "Describe demo", handle: () => app.schemaDocument() },
    echo: {
      short: "Echo a word",
      positionals: [{ name: "WORD", required: true }],
      handle: (inv) => inv.args,
    },
  },
});
process.exitCode = await app.run();
