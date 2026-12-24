import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { Ajv } from "ajv";
const load = (file) =>
  JSON.parse(
    readFileSync(new URL("../../spec/" + file, import.meta.url), "utf8"),
  );
const validate = new Ajv({ strict: false }).compile(
  load("cli-contract.schema.json"),
);
function stream(value, want) {
  if (!want) return;
  switch (want.class) {
    case "empty":
      assert.equal(value, "");
      break;
    case "non-empty":
      assert.ok(value);
      break;
    case "prefix":
      assert.ok(value.startsWith(want.text));
      break;
    case "plain-text":
      assert.ok(value.trim());
      assert.throws(() => JSON.parse(value));
      break;
    case "json-value":
      JSON.parse(value);
      break;
    case "json-matches": {
      let actual = JSON.parse(value);
      for (const key of want.pointer.split("/").slice(1))
        actual = actual[key.replaceAll("~1", "/").replaceAll("~0", "~")];
      assert.deepEqual(actual, want.equals);
      return;
    }
    default:
      assert.fail(want.class);
  }
  if ("equals" in want) assert.equal(value, want.equals);
}
import { constants } from "node:os";
const index = load("index.json");
assert.equal(index.fixtureVersion, 1);
for (const entry of index.fixtures) {
  const { document, cases } = load(entry.path);
  assert.ok(validate(document));
  for (const { id, argv, signal, expect } of cases)
    test(entry.id + "/" + id, () => {
      const child = spawnSync(
        process.execPath,
        ["tests/fixture.mjs", JSON.stringify({ document, argv, signal })],
        { encoding: "utf8", timeout: 15000, killSignal: "SIGKILL" },
      );
      assert.ifError(child.error);
      assert.equal(
        child.signal ? 128 + constants.signals[child.signal] : child.status,
        expect.exit,
        child.stderr,
      );
      if (signal && document.handler_owned_signals)
        assert.deepEqual(JSON.parse(child.stdout), { received: signal });
      stream(child.stdout, expect.stdout);
      stream(child.stderr, expect.stderr);
    });
}
