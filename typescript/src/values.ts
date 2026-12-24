import { isDeepStrictEqual } from "node:util";

export type Value = string | number | boolean | string[];
export type Flag = {
  kind: "string" | "bool" | "integer" | "duration" | "duration_ms" | "repeat";
  default: Value;
  usage: string;
  short?: string;
  required?: boolean;
};
export type Flags = Record<string, Flag>;
export class UsageError extends Error {}
const units: Record<string, bigint> = {
  ns: 1n,
  us: 1000n,
  μs: 1000n,
  µs: 1000n,
  ms: 1000000n,
  s: 1000000000n,
  m: 60000000000n,
  h: 3600000000000n,
};
function duration(raw: string) {
  let rest = raw.replace(/^[+-]/, ""),
    sign = raw.startsWith("-") ? "-" : "",
    ns = 0n;
  if (rest === "0") return "0s";
  if (!rest) throw new UsageError("empty duration");
  while (rest) {
    const part = /^(\d+(?:\.\d*)?|\.\d+)(ns|us|µs|μs|ms|s|m|h)/.exec(rest);
    if (!part || part[1].length > 1000)
      throw new UsageError(`invalid duration: ${raw}`);
    const [whole, fraction = ""] = part[1].split(".");
    ns +=
      (BigInt(whole + fraction) * units[part[2]]) /
      10n ** BigInt(fraction.length);
    rest = rest.slice(part[0].length);
  }
  if (ns > 2n ** 63n - (sign ? 0n : 1n))
    throw new UsageError("duration overflow");
  if (!ns) return "0s";
  const unit =
    ns >= units.s ? "s" : ns >= units.ms ? "ms" : ns >= units.us ? "µs" : "ns";
  const hours = ns / units.h,
    minutes = (ns % units.h) / units.m;
  if (hours) sign += `${hours}h`;
  if (hours || minutes) sign += `${minutes}m`;
  ns %= units.m;
  const divisor = units[unit],
    frac = String(ns % divisor)
      .padStart(String(divisor).length - 1, "0")
      .replace(/0+$/, "");
  return `${sign}${ns / divisor}${frac ? "." + frac : ""}${unit}`;
}
export function validInteger(kind: Flag["kind"], value: unknown) {
  return (
    typeof value === "number" &&
    Number.isSafeInteger(value) &&
    (kind !== "duration_ms" || Math.abs(value) <= 9_223_372_036_854)
  );
}
export function parse(kind: Flag["kind"], raw: string) {
  switch (kind) {
    case "duration":
      return duration(raw);
    case "bool":
      if (["true", "True", "TRUE", "t", "T", "1"].includes(raw)) return true;
      if (["false", "False", "FALSE", "f", "F", "0"].includes(raw))
        return false;
      break;
    case "integer":
    case "duration_ms":
      if (/^[+-]?\d+$/.test(raw) && validInteger(kind, Number(raw)))
        return Number(raw);
      break;
    default:
      return raw;
  }
  throw new UsageError(`invalid ${kind}: ${raw}`);
}
type Expr =
  | { op: "and" | "or"; exprs: Expr[] }
  | { op: "not"; expr: Expr }
  | {
      op: "present" | "absent" | "truthy" | "falsy" | "eq" | "in" | "notIn";
      field: string;
      value?: Value;
      values?: Value[];
    };
export type Rule =
  | { type: "anyOf"; rules: Rule[] }
  | { type: "eitherOf"; group: string; branches: Record<string, Rule[]> }
  | { type: "requires" | "enabledWhen"; field?: string; when: Expr }
  | { type: "disables"; targets: string[]; when: Expr };
export type InputRule = Rule & { reason?: string };
type Values = Record<string, Value>;
function condition(expr: Expr, flags: Flags): (values: Values) => boolean {
  if ("exprs" in expr) {
    if (!expr.exprs.length) throw Error("empty logical expression");
    const children = expr.exprs.map((e) => condition(e, flags));
    return (v) =>
      expr.op === "and"
        ? children.every((f) => f(v))
        : children.some((f) => f(v));
  }
  if ("expr" in expr) {
    const child = condition(expr.expr, flags);
    return (v) => !child(v);
  }
  const key = expr.field;
  if (!Object.hasOwn(flags, key)) throw Error(`unknown flag ${key}`);
  const comparisons = expr.op === "eq" ? [expr.value] : expr.values;
  if (
    ["eq", "in", "notIn"].includes(expr.op) &&
    (!comparisons ||
      comparisons.some(
        (v) =>
          v === undefined ||
          (flags[key].kind === "duration" &&
            (typeof v !== "string" || duration(v) !== v)) ||
          (flags[key].kind === "duration_ms" &&
            !validInteger("duration_ms", v)),
      ))
  )
    throw Error(`invalid comparison for ${key}`);
  return (values) => {
    const value = values[key];
    const equal = (candidate: Value | undefined) =>
      value === candidate ||
      (Array.isArray(value) && isDeepStrictEqual(value, candidate));
    switch (expr.op) {
      case "present":
        return Object.hasOwn(values, key);
      case "absent":
        return !Object.hasOwn(values, key);
      case "truthy":
        return !!value;
      case "falsy":
        return !value;
      case "eq":
        return equal(expr.value);
      case "in":
        return expr.values!.some(equal);
      case "notIn":
        return !expr.values!.some(equal);
      default:
        throw Error("invalid input expression");
    }
  };
}
export function validateDependencies(rules: Rule[]) {
  const edges = new Map<string, Set<string>>();
  function collect(target: string, expr: Expr) {
    if ("exprs" in expr) {
      for (const nested of expr.exprs) collect(target, nested);
    } else if ("expr" in expr) collect(target, expr.expr);
    else if (expr.field !== target) {
      if (!edges.has(target)) edges.set(target, new Set());
      edges.get(target)!.add(expr.field);
    }
  }
  function add(rule: Rule) {
    if (rule.type === "anyOf") rule.rules.forEach(add);
    else if (rule.type === "eitherOf")
      Object.values(rule.branches).flat().forEach(add);
    else if (rule.type === "requires" && rule.field)
      collect(rule.field, rule.when);
    else if (rule.type === "disables")
      for (const key of rule.targets) collect(key, rule.when);
  }
  rules.forEach(add);
  const visiting = new Set<string>();
  function visit(field: string) {
    if (visiting.has(field))
      throw Error(
        `dependency cycle: ${[...visiting, field].join(" -> ")}; use enabledWhen for mutual gates`,
      );
    visiting.add(field);
    for (const dependency of edges.get(field) ?? []) visit(dependency);
    visiting.delete(field);
    edges.delete(field);
  }
  for (const field of edges.keys()) visit(field);
}
export function compile(rule: Rule, flags: Flags): (values: Values) => boolean {
  if (rule.type === "anyOf") {
    if (!rule.rules.length) throw Error("anyOf requires rules");
    const children = rule.rules.map((r) => compile(r, flags));
    return (v) => children.some((f) => f(v));
  }
  if (rule.type === "eitherOf") {
    const groups = Object.values(rule.branches);
    if (!groups.length || groups.some((group) => !group.length))
      throw Error("eitherOf requires nonempty branches");
    const branches = groups.map((rs) => rs.map((r) => compile(r, flags)));
    return (v) => branches.filter((b) => b.every((f) => f(v))).length === 1;
  }
  const test = condition(rule.when, flags);
  for (const key of rule.type === "disables"
    ? rule.targets
    : rule.field
      ? [rule.field]
      : [])
    if (!Object.hasOwn(flags, key)) throw Error(`unknown flag ${key}`);
  if (rule.type === "disables")
    return (v) => !test(v) || !rule.targets.some((k) => Object.hasOwn(v, k));
  return (v) => (!!rule.field && !Object.hasOwn(v, rule.field)) || test(v);
}
