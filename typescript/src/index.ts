import { Ajv } from "ajv";
import { existsSync, readFileSync } from "node:fs";
import {
  compile,
  validateDependencies,
  validInteger,
  parse,
  UsageError,
  type Flags,
  type InputRule,
  type Value,
} from "./values.js";
export { UsageError, type Flag, type InputRule } from "./values.js";
const packaged = new URL("./schema.json", import.meta.url);
const schemaPath =
  !existsSync(packaged) &&
  existsSync(new URL("../src/index.ts", import.meta.url))
    ? new URL("../../spec/cli-contract.schema.json", import.meta.url)
    : packaged;
const validate = new Ajv({ strict: false }).compile(
  JSON.parse(readFileSync(schemaPath, "utf8")),
);
export interface Invocation {
  path: string[];
  args: string[];
  values: Record<string, Value>;
  supplied: Record<string, true>;
}
export interface Command {
  short: string;
  long?: string;
  flags?: Flags;
  positionals?: { name: string; required?: boolean; variadic?: boolean }[];
  no_interspersed?: boolean;
  input_rules?: InputRule[];
  availability?: object[];
  output?: {
    mode: "json" | "raw" | "none";
    success_exit_codes: number[];
    json_pointer?: string;
  };
  subcommands?: Record<string, Command>;
  handle?: (inv: Invocation) => unknown;
}
export interface App {
  name: string;
  version?: string;
  commands: Record<string, Command>;
  common_flags?: Flags;
  bareHelp?: boolean;
  handler_owned_signals?: boolean;
  exit_codes?: object;
  conditions?: object;
}
export type Adapter = (
  result: unknown,
  error?: Error,
) => { code: number; value: unknown };
const defaultAdapter: Adapter = (result, error) =>
  error
    ? {
        code: error instanceof UsageError ? 2 : 1,
        value: { error: error.message },
      }
    : { code: 0, value: result };
interface Node {
  doc: Record<string, unknown>;
  children: Map<string, Node>;
  flags: Flags;
  command: Command;
  checks: ((v: Invocation["values"]) => void)[];
}
function build(
  name: string,
  source: Command,
  inherited: Flags,
  common: Flags,
): Node {
  const { handle, subcommands, ...data } = source;
  const cmd = structuredClone(data),
    ps = cmd.positionals ?? [];
  if (!!subcommands === !!handle || (subcommands && ps.length))
    throw Error("choose handler or subcommands");
  if (
    subcommands &&
    (cmd.no_interspersed ||
      cmd.output ||
      cmd.input_rules?.length ||
      cmd.availability?.length)
  )
    throw Error("rules, output and no_interspersed require a leaf command");
  const flags = { ...inherited, ...cmd.flags },
    shorts = new Set<string>(Object.hasOwn(flags, "help") ? [] : ["h"]);
  for (const [key, f] of Object.entries(flags)) {
    if (
      (key === "help" && f.kind !== "bool") ||
      (Object.hasOwn(inherited, key) &&
        Object.hasOwn(cmd.flags ?? {}, key) &&
        (Object.hasOwn(common, key) || inherited[key].kind !== f.kind)) ||
      (f.short && shorts.has(f.short))
    )
      throw Error(`duplicate or reserved flag ${key}`);
    if (f.short) shorts.add(f.short);
    if (f.kind === "duration") f.default = parse("duration", String(f.default));
    if (
      ["integer", "duration_ms"].includes(f.kind) &&
      !validInteger(f.kind, f.default)
    )
      throw Error("unsafe integer");
  }
  const children = new Map(
    Object.entries(subcommands ?? {}).map(([k, c]) => [
      k,
      build(k, c, flags, common),
    ]),
  );
  const labels = ps.map((p, i) => {
    if (
      (p.variadic && i !== ps.length - 1) ||
      (p.required && i && !ps[i - 1].required)
    )
      throw Error("invalid positional order");
    const suffix = p.variadic ? "..." : "";
    return p.required ? `<${p.name}>${suffix}` : `[${p.name}${suffix}]`;
  });
  const doc: Record<string, unknown> = {
    ...cmd,
    use: [name, ...labels].join(" "),
    url_positional: ps.length === 1 && !!ps[0].required,
  };
  if (subcommands)
    doc.subcommands = Object.fromEntries(
      [...children].map(([k, n]) => [k, n.doc]),
    );
  const checks = (cmd.input_rules ?? []).map((rule) => {
    const test = compile(rule, flags);
    return (values: Invocation["values"]) => {
      if (!test(values)) throw new UsageError(rule.reason || "invalid input");
    };
  });
  validateDependencies(cmd.input_rules ?? []);
  return { doc, children, flags, checks, command: { ...cmd, handle } };
}
function flag(
  token: string,
  tokens: Iterator<string>,
  flags: Flags,
  inv: Invocation,
) {
  const [name, ...tail] = token.replace(/^--?/, "").split("=");
  let value = tail.length ? tail.join("=") : undefined;
  if (!Object.hasOwn(flags, "help"))
    flags = {
      ...flags,
      help: { kind: "bool", short: "h", usage: "help", default: false },
    };
  const aliases = new Map(Object.entries(flags).map(([k, f]) => [f.short, k]));
  const keys: string[] = [];
  const unknown = () => new UsageError(`unknown flag ${token}`);
  function shorthand() {
    for (const letter of name) {
      const key = aliases.get(letter);
      if (!key) return false;
      if (flags[key].kind !== "bool") return true;
    }
    return true;
  }
  if (token.startsWith("--") || (Object.hasOwn(flags, name) && !shorthand()))
    keys.push(name);
  else
    for (let i = 0; i < name.length; i++) {
      const key = aliases.get(name[i]);
      if (!key) throw unknown();
      keys.push(key);
      if (flags[key].kind !== "bool") {
        if (name.slice(i + 1)) value = [name.slice(i + 1), ...tail].join("=");
        break;
      }
    }
  if (!keys.length) throw unknown();
  keys.forEach((key, i) => {
    if (!Object.hasOwn(flags, key)) throw unknown();
    const { kind } = flags[key];
    const raw =
      (i === keys.length - 1 ? value : undefined) ??
      (kind === "bool" ? "true" : tokens.next().value);
    if (raw === undefined) throw new UsageError(`missing value for ${key}`);
    const previous = inv.values[key];
    inv.values[key] =
      kind === "repeat"
        ? [...(Array.isArray(previous) ? previous : []), raw]
        : parse(kind, raw);
    inv.supplied[key] = true;
  });
}
function validateAvailability(node: Node, conditions: object) {
  function check(expr: object): void {
    if ("expr" in expr && expr.expr instanceof Object) return check(expr.expr);
    if ("exprs" in expr && Array.isArray(expr.exprs))
      return expr.exprs.forEach(check);
    if (
      !("op" in expr) ||
      !["cond", "condEq", "condIn"].includes(String(expr.op)) ||
      "field" in expr ||
      !("condition" in expr) ||
      typeof expr.condition !== "string" ||
      !Object.hasOwn(conditions, expr.condition)
    )
      throw Error("invalid availability expression");
  }
  function visit(rule: object) {
    if ("when" in rule && rule.when instanceof Object) check(rule.when);
    if ("rules" in rule && Array.isArray(rule.rules)) rule.rules.forEach(visit);
    if ("branches" in rule && rule.branches instanceof Object)
      for (const group of Object.values(rule.branches)) group.forEach(visit);
  }
  node.command.availability?.forEach(visit);
  for (const child of node.children.values())
    validateAvailability(child, conditions);
}
export function defineApp(app: App) {
  if (Object.hasOwn(app, "signals"))
    throw Error("signal codes are library-owned");
  const {
    commands,
    common_flags = {},
    conditions,
    bareHelp = false,
    ...metadata
  } = app;
  const root = build(
    app.name,
    { short: app.name, subcommands: commands, flags: common_flags },
    {},
    common_flags,
  );
  const doc = structuredClone({
    ...metadata,
    schema: "cli-contract/cli-schema/v1",
    commands: root.doc.subcommands,
    ...(Object.keys(root.flags).length ? { common_flags: root.flags } : {}),
    ...(conditions && Object.keys(conditions).length ? { conditions } : {}),
    ...(app.handler_owned_signals
      ? {}
      : { signals: { SIGINT: 130, SIGTERM: 143 } }),
  });
  if (!validate(doc)) throw Error(JSON.stringify(validate.errors));
  validateAvailability(root, app.conditions ?? {});
  async function run(
    argv = process.argv.slice(2),
    adapter: Adapter = defaultAdapter,
  ) {
    let node = root,
      topic = false;
    const inv: Invocation = {
      path: [],
      args: [],
      values: Object.create(null),
      supplied: Object.create(null),
    };
    let result: unknown, error: Error | undefined;
    try {
      const tokens = argv.values();
      for (const token of tokens) {
        if (!topic) {
          if (token === "--version" && node === root && doc.version) {
            console.log(doc.name, doc.version);
            return 0;
          }
          if (token === "--") {
            inv.args.push(...tokens);
            break;
          }
          if (token.startsWith("-") && token !== "-") {
            flag(token, tokens, node.flags, inv);
            if (inv.values.help) {
              topic = true;
              break;
            }
            continue;
          }
          if (node === root && token === "help") {
            topic = true;
            continue;
          }
          if (!node.children.size) {
            inv.args.push(token);
            if (node.command.no_interspersed) {
              inv.args.push(...tokens);
              break;
            }
            continue;
          }
        }
        if (topic && token.startsWith("-") && token !== "-") {
          if (token === "--") break;
          flag(token, tokens, node.flags, inv);
          continue;
        }
        const child = node.children.get(token);
        if (!child && topic && node !== root) break;
        if (!child) throw new UsageError(`unknown command ${token}`);
        node = child;
        inv.path.push(token);
      }
      const cmd = node.command,
        ps = cmd.positionals ?? [];
      if (node === root && !topic && !bareHelp)
        throw new UsageError("missing subcommand");
      if (topic || (node === root && !inv.args.length)) {
        console.log(
          "Usage:",
          ...(inv.path.length
            ? [doc.name, ...inv.path.slice(0, -1), node.doc.use]
            : [doc.name]),
        );
        console.log(cmd.long || cmd.short);
        for (const [k, c] of node.children) console.log(k, c.command.short);
        for (const [k, f] of Object.entries(node.flags))
          console.log("--" + k, f.usage);
        return 0;
      }
      if (node.children.size)
        throw new UsageError(
          "requires a subcommand: " + [...node.children.keys()].join(", "),
        );
      if (
        inv.args.length < ps.filter((p) => p.required).length ||
        (inv.args.length > ps.length && !ps.at(-1)?.variadic)
      )
        throw new UsageError("wrong number of arguments");
      for (const [k, f] of Object.entries(node.flags))
        if (f.required && !inv.supplied[k])
          throw new UsageError(`missing --${k}`);
      for (const check of node.checks) check(inv.values);
      for (const [k, f] of Object.entries(node.flags))
        if (!inv.supplied[k])
          inv.values[k] =
            f.kind === "duration"
              ? parse("duration", String(f.default))
              : structuredClone(f.default);
      result = await cmd.handle!(inv);
    } catch (e) {
      error = e instanceof Error ? e : new Error(String(e));
      const path = inv.path.join(" ");
      console.error(
        (path
          ? path +
            (error.message.startsWith("requires a subcommand:") ? " " : ": ")
          : "") + error.message,
      );
    }
    const { code, value } = adapter(result, error);
    switch (node.command.output?.mode ?? "json") {
      case "json":
        try {
          const json = JSON.stringify(value ?? null, (_, item) => {
            if (typeof item === "number" && !Number.isFinite(item))
              throw Error("non-finite number");
            return item;
          });
          if (json === undefined) throw Error("not a JSON value");
          console.log(json);
        } catch (e) {
          console.error(
            "cannot write JSON output:",
            e instanceof Error ? e.message : String(e),
          );
          return 1;
        }
        break;
      case "raw":
        process.stdout.write(error ? error.message : String(value));
    }
    return code;
  }
  return { schemaDocument: () => structuredClone(doc), run };
}
