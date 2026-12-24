import { test } from "node:test";
import assert from "node:assert/strict";
import { defineApp } from "../dist/index.js";
function wait(kind, value) {
  return defineApp({
    name: "demo",
    commands: {
      run: {
        short: "delay",
        flags: {
          wait: {
            kind,
            default: kind === "duration" ? "0s" : 0,
            usage: "delay",
          },
        },
        input_rules: [
          {
            type: "requires",
            when: { op: "eq", field: "wait", value },
            reason: "wrong delay",
          },
        ],
        handle: async (inv) => inv.values.wait,
      },
    },
  });
}
test("rules see normalized inputs but not defaults", async () => {
  const app = wait("duration", "1m30s");
  assert.equal(await app.run(["run"]), 2);
  assert.equal(await app.run(["run", "--wait=90s"]), 0);
  assert.equal(await app.run(["run", "--wait=bad"]), 2);
});
test("milliseconds require integers", async () => {
  assert.throws(() => wait("duration_ms", 1.5));
  const app = wait("duration_ms", 1500);
  assert.equal(await app.run(["run", "--wait=1500"]), 0);
  assert.equal(await app.run(["run", "--wait=1.5s"]), 2);
});
