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
test("attached shorthand value takes precedence over long flag", async () => {
  let actual;
  const app = defineApp({
    name: "demo",
    commands: {
      run: {
        short: "run",
        flags: {
          agent: { kind: "string", usage: "agent", default: "" },
          address: {
            short: "a",
            kind: "string",
            usage: "address",
            default: "",
          },
        },
        handle: (inv) => {
          actual = inv.values.address;
        },
      },
    },
  });
  assert.equal(await app.run(["run", "-agent"]), 0);
  assert.equal(actual, "gent");
});
test("reject noncanonical comparisons", () =>
  assert.throws(() => wait("duration", "90s")));
test("help and one-letter long names", async () => {
  let called = 0;
  const app = defineApp({
    name: "demo",
    commands: {
      run: {
        short: "run",
        flags: {
          x: { kind: "bool", usage: "x", default: false },
          verbose: {
            kind: "bool",
            short: "v",
            usage: "verbose",
            default: false,
          },
        },
        handle: (inv) => {
          if (inv.values.x) called++;
          else throw Error("unexpected handler");
        },
      },
    },
  });
  for (const token of ["-x", "-help", "-vh"])
    assert.equal(await app.run(["run", token]), 0);
  assert.equal(called, 1);
});
