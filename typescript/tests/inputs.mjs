import { test } from "node:test";
import assert from "node:assert/strict";
import { defineApp } from "../dist/index.js";
test("disables rejects only a supplied target", async (t) => {
  const errors = t.mock.method(console, "error", () => {});
  const flag = { kind: "string", usage: "input", default: "" };
  const app = defineApp({
    name: "demo",
    commands: {
      run: {
        short: "run",
        flags: { prompt: flag, "prompt-file": flag },
        input_rules: [
          {
            type: "disables",
            targets: ["prompt"],
            when: { op: "present", field: "prompt-file" },
            reason: "choose one input",
          },
        ],
        handle: () => true,
      },
    },
  });
  assert.equal(await app.run(["run", "--prompt-file", "file"]), 0);
  assert.equal(
    await app.run(["run", "--prompt-file", "file", "--prompt", "hi"]),
    2,
  );
  assert.match(errors.mock.calls[0].arguments[0], /choose one input/);
});
test("repeat comparisons use ordered values, not array identity", async () => {
  for (const op of ["eq", "in", "notIn"]) {
    const tags = ["a", "b"];
    const when = {
      op,
      field: "tag",
      ...(op === "eq" ? { value: tags } : { values: [tags] }),
    };
    const app = defineApp({
      name: "demo",
      commands: {
        run: {
          short: "run",
          flags: { tag: { kind: "repeat", usage: "tag", default: [] } },
          input_rules: [{ type: "requires", when }],
          handle: () => true,
        },
      },
    });
    assert.equal(
      await app.run(["run", "--tag=a", "--tag=b"]),
      op === "notIn" ? 2 : 0,
    );
    assert.equal(
      await app.run(["run", "--tag=b", "--tag=a"]),
      op === "notIn" ? 0 : 2,
    );
  }
});
test("repeat replaces defaults then appends in order", async () => {
  const seen = [];
  const app = defineApp({
    name: "demo",
    commands: {
      run: {
        short: "run",
        flags: {
          tag: { kind: "repeat", short: "t", usage: "tag", default: ["base"] },
        },
        handle: (inv) => seen.push(inv.values.tag),
      },
    },
  });
  assert.equal(await app.run(["run", "--tag", "first", "-tsecond"]), 0);
  assert.equal(await app.run(["run"]), 0);
  assert.deepEqual(seen, [["first", "second"], ["base"]]);
});
test("a common required flag needs explicit input even at its default", async (t) => {
  const errors = t.mock.method(console, "error", () => {});
  const app = defineApp({
    name: "demo",
    common_flags: {
      profile: {
        kind: "string",
        required: true,
        default: "main",
        usage: "profile",
      },
    },
    commands: { run: { short: "run", handle: () => true } },
  });
  assert.equal(await app.run(["run"]), 2);
  assert.match(errors.mock.calls[0].arguments[0], /missing --profile/);
  assert.equal(await app.run(["run", "--profile", "main"]), 0);
});
test("bare root help is opt-in and does not change the document", async (t) => {
  const log = t.mock.method(console, "log", () => {});
  const err = t.mock.method(console, "error", () => {});
  const options = {
    name: "demo",
    commands: { run: { short: "run", handle: () => true } },
  };
  const app = defineApp(options);
  assert.equal(await app.run([]), 2);
  assert.match(err.mock.calls[0].arguments[0], /missing subcommand/);
  const optedIn = defineApp({ ...options, bareHelp: true });
  assert.deepEqual(optedIn.schemaDocument(), app.schemaDocument());
  for (const [target, argv] of [
    [optedIn, []],
    [app, ["help"]],
    [app, ["--help"]],
  ]) {
    log.mock.resetCalls();
    assert.equal(await target.run(argv), 0);
    assert.equal(log.mock.calls[0].arguments.join(" "), "Usage: demo");
  }
});
test("duration uses fractional seconds after minutes", async () => {
  for (const [raw, canonical] of [
    ["1m999ms", "1m0.999s"],
    ["1h0m500ms", "1h0m0.5s"],
  ])
    assert.equal(
      await wait("duration", canonical).run(["run", "--wait=" + raw]),
      0,
    );
});
test("invalid JSON results fail instead of silently writing null", async () => {
  for (const value of [{ n: NaN }, Infinity, 1n]) {
    const app = defineApp({
      name: "demo",
      commands: { run: { short: "run", handle: () => value } },
    });
    assert.equal(await app.run(["run"]), 1);
  }
});
test("required variadic syntax and output pointer", () => {
  const app = defineApp({
    name: "demo",
    commands: {
      send: {
        short: "send",
        positionals: [{ name: "ITEM", required: true, variadic: true }],
        output: {
          mode: "json",
          json_pointer: "/result",
          success_exit_codes: [0],
        },
        handle: () => ({ result: 1 }),
      },
    },
  });
  const cmd = app.schemaDocument().commands.send;
  assert.equal(cmd.use, "send <ITEM>...");
  assert.equal(cmd.output.json_pointer, "/result");
});
test("empty rule groups are invalid", () => {
  const declare = (rule) =>
    defineApp({
      name: "demo",
      commands: {
        run: { short: "run", input_rules: [rule], handle: () => true },
      },
    });
  for (const rule of [
    { type: "anyOf", rules: [] },
    { type: "eitherOf", group: "g", branches: {} },
    { type: "eitherOf", group: "g", branches: { x: [] } },
    ...["and", "or"].map((op) => ({
      type: "requires",
      when: { op, exprs: [] },
    })),
  ])
    assert.throws(() => declare(rule));
});
test("Go accepts bare zero", async () =>
  assert.equal(await wait("duration", "0s").run(["run", "--wait=0"]), 0));
test("help keeps the resolved topic, version stays at the root", async () => {
  const app = defineApp({
    name: "demo",
    version: "1",
    commands: {
      fetch: {
        short: "fetch",
        handle: () => {
          throw Error("unexpected dispatch");
        },
      },
    },
  });
  assert.equal(await app.run(["help", "fetch", "extra"]), 0);
  assert.equal(await app.run(["help", "extra", "fetch"]), 2);
  assert.equal(await app.run(["--version", "fetch"]), 0);
});
test("help resolves nested commands across common flags", async (t) => {
  const log = t.mock.method(console, "log", () => {});
  const app = defineApp({
    name: "demo",
    common_flags: { json: { kind: "bool", usage: "json", default: false } },
    commands: {
      store: {
        short: "store",
        subcommands: { path: { short: "path", handle: () => true } },
      },
    },
  });
  assert.equal(await app.run(["help", "store", "--json", "path"]), 0);
  assert.equal(log.mock.calls[0].arguments.join(" "), "Usage: demo store path");
});
test("reject ordering cycles but allow mutual enablement", () => {
  const declare = (type) =>
    defineApp({
      name: "demo",
      commands: {
        run: {
          short: "run",
          handle: () => true,
          flags: Object.fromEntries(
            ["a", "b"].map((k) => [
              k,
              { kind: "bool", usage: k, default: false },
            ]),
          ),
          input_rules: ["a", "b"].map((field, i) => ({
            type,
            field,
            when: { op: "not", expr: { op: "absent", field: i ? "a" : "b" } },
          })),
        },
      },
    });
  assert.throws(() => declare("requires"), /dependency cycle/);
  declare("enabledWhen");
});
test("unsafe integers never silently round", async () => {
  const app = defineApp({
    name: "demo",
    commands: {
      run: {
        short: "run",
        flags: { count: { kind: "integer", usage: "count", default: 0 } },
        handle: () => true,
      },
    },
  });
  assert.equal(await app.run(["run", "--count=9007199254740993"]), 2);
});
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
test("milliseconds stay in signed nanosecond range", async () => {
  const max = 9223372036854;
  for (const value of [max, -max]) {
    assert.throws(() => wait("duration_ms", value * 2));
    assert.equal(
      await wait("duration_ms", value).run(["run", `--wait=${value}`]),
      0,
    );
    const app = defineApp({
      name: "demo",
      commands: {
        run: {
          short: "wait",
          flags: { wait: { kind: "duration_ms", usage: "wait", default: 0 } },
          handle: () => true,
        },
      },
    });
    assert.equal(await app.run(["run", `--wait=${value * 2}`]), 2);
  }
});
test("groups cannot declare leaf rules or output", () => {
  const subcommands = { run: { short: "run", handle: () => true } };
  for (const options of [
    { no_interspersed: true },
    { output: { mode: "json", success_exit_codes: [0] } },
    {
      availability: [
        { type: "requires", when: { op: "cond", condition: "ok" } },
      ],
    },
  ])
    assert.throws(() =>
      defineApp({
        name: "demo",
        conditions: { ok: { type: "boolean" } },
        commands: { group: { short: "group", subcommands, ...options } },
      }),
    );
});
test("availability uses declared conditions only", () => {
  const declare = (expr) =>
    defineApp({
      name: "demo",
      conditions: { ok: { type: "boolean" } },
      commands: {
        run: {
          short: "run",
          handle: () => true,
          availability: [{ type: "requires", when: { op: "not", expr } }],
        },
      },
    });
  declare({ op: "cond", condition: "ok" });
  assert.throws(() => declare({ op: "cond", condition: "other" }));
  assert.throws(() => declare({ op: "truthy", field: "ok" }));
});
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
test("signals are library owned and empty sections omitted", () => {
  const app = {
    name: "demo",
    commands: { run: { short: "run", handle: () => true } },
    common_flags: {},
    conditions: {},
  };
  const doc = defineApp(app).schemaDocument();
  assert.deepEqual(doc.signals, { SIGINT: 130, SIGTERM: 143 });
  assert.ok(!("common_flags" in doc) && !("conditions" in doc));
  assert.throws(() => defineApp({ ...app, signals: { SIGINT: 1 } }));
  assert.ok(
    !(
      "signals" in
      defineApp({ ...app, handler_owned_signals: true }).schemaDocument()
    ),
  );
});
test("only same-kind persistent flags can be shadowed", async () => {
  const x = { kind: "string", default: "parent", usage: "x", short: "x" };
  let value;
  const run = {
    short: "run",
    flags: { x: { ...x, default: "child" } },
    handle: (inv) => {
      value = inv.values.x;
    },
  };
  const commands = {
    group: { short: "group", flags: { x }, subcommands: { run } },
  };
  const app = defineApp({ name: "demo", commands });
  assert.equal(await app.run(["group", "run"]), 0);
  assert.equal(value, "child");
  assert.equal(await app.run(["group", "run", "-x", "explicit"]), 0);
  assert.equal(value, "explicit");
  assert.throws(() =>
    defineApp({ name: "demo", commands: { run }, common_flags: { x } }),
  );
  run.flags.x = { kind: "bool", default: false, usage: "x" };
  assert.throws(() => defineApp({ name: "demo", commands }));
});
