import re


class UsageError(ValueError):
    pass


UNITS = {
    "ns": 1,
    "us": 1000,
    "µs": 1000,
    "μs": 1000,
    "ms": 10**6,
    "s": 10**9,
    "m": 60 * 10**9,
    "h": 3600 * 10**9,
}
PART = re.compile(r"([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(ns|us|µs|μs|ms|s|m|h)")


def duration(value):
    sign = "-" if value.startswith("-") else ""
    rest = value[1:] if value.startswith(("+", "-")) else value
    if rest == "0":
        return "0s"
    if not rest:
        raise UsageError("empty duration")
    ns = 0
    while rest:
        match = PART.match(rest)
        if not match:
            raise UsageError(f"invalid duration: {value}")
        amount, unit = match.groups()
        whole, _, fraction = amount.partition(".")
        digits = (whole or "0") + fraction
        if len(digits) > 1000:
            raise UsageError("duration too long")
        ns += int(digits) * UNITS[unit] // 10 ** len(fraction)
        rest = rest[match.end() :]
    if ns > 2**63 - (not sign):
        raise UsageError("duration overflow")
    if not ns:
        return "0s"
    if ns >= 10**9:
        hours, ns = divmod(ns, UNITS["h"])
        minutes, ns = divmod(ns, UNITS["m"])
        if hours:
            sign += f"{hours}h"
        if hours or minutes:
            sign += f"{minutes}m"
        unit = "s"
    else:
        unit = "ms" if ns >= 10**6 else "µs" if ns >= 1000 else "ns"
    whole, fraction = divmod(ns, UNITS[unit])
    tail = (
        "." + str(fraction).zfill(len(str(UNITS[unit])) - 1).rstrip("0")
        if fraction
        else ""
    )
    return f"{sign}{whole}{tail}{unit}"


def integer(value):
    if (
        type(value) not in (int, float)
        or not -(2**63) <= value < 2**63
        or int(value) != value
    ):
        raise UsageError("expected a signed 64-bit integer")
    return int(value)


def milliseconds(value):
    if (
        type(value) not in (int, float)
        or not abs(value) <= (2**63 - 1) // 10**6
        or int(value) != value
    ):
        raise UsageError("expected whole milliseconds in duration range")
    return int(value)


def parse(kind, value):
    if kind == "duration":
        return duration(value)
    if kind == "bool":
        if value in ("1", "t", "T", "true", "True", "TRUE"):
            return True
        if value in ("0", "f", "F", "false", "False", "FALSE"):
            return False
    elif kind in ("integer", "duration_ms"):
        if re.fullmatch("[+-]?[0-9]+", value) and len(value) < 1000:
            number = int(value)
            if kind == "duration_ms":
                return milliseconds(number)
            return integer(number)
    else:
        return value
    raise UsageError(f"invalid {kind}: {value}")


def matches(expr, values):
    op = expr["op"]
    if op == "not":
        return not matches(expr["expr"], values)
    if op in ("and", "or"):
        return (all if op == "and" else any)(matches(e, values) for e in expr["exprs"])
    name = expr["field"]
    value = values.get(name)
    if op == "present":
        return name in values
    if op == "absent":
        return name not in values
    if op == "truthy":
        return bool(value)
    if op == "falsy":
        return not value

    def equal(candidate):
        return (
            isinstance(value, bool) == isinstance(candidate, bool)
            and value == candidate
        )

    if op == "eq":
        return equal(expr["value"])
    if op in ("in", "notIn"):
        return any(map(equal, expr["values"])) == (op == "in")
    raise ValueError(f"unsupported field operator: {op}")


def violations(rule, values):
    kind = rule["type"]
    reason = rule.get("reason")
    if kind in ("anyOf", "eitherOf"):
        groups = (
            [[r] for r in rule["rules"]]
            if kind == "anyOf"
            else rule["branches"].values()
        )
        passed = 0
        failures = {}
        for group in groups:
            valid = True
            for child in group:
                for key, message in violations(child, values):
                    valid = False
                    failures.setdefault(key, reason or message)
            passed += valid
        if passed == 0:
            yield from failures.items()
        elif kind == "eitherOf" and passed > 1:
            yield next(iter(groups))[0].get("field"), reason or "invalid input"
    elif kind == "disables":
        if matches(rule["when"], values):
            for key in values.keys() & set(rule["targets"]):
                yield key, reason or "invalid input"
    elif ("field" not in rule or rule["field"] in values) and not matches(
        rule["when"], values
    ):
        yield rule.get("field"), reason or "invalid input"


def validate_rules(rules, *, flags=None, conditions=None):
    def check(expr):
        op = expr.get("op")
        operand = {
            "not": "expr",
            "and": "exprs",
            "or": "exprs",
            "eq": "value",
            "in": "values",
            "notIn": "values",
            "condEq": "value",
            "condIn": "values",
        }.get(op)
        if not op or (operand and operand not in expr):
            raise ValueError(f"missing operand for {op}")
        if op == "not":
            return check(expr["expr"])
        if op in ("and", "or"):
            for child in expr["exprs"]:
                check(child)
            return
        if conditions is not None:
            if (
                op not in ("cond", "condEq", "condIn")
                or "field" in expr
                or expr.get("condition") not in conditions
            ):
                raise ValueError("invalid availability expression")
            return
        if (
            "condition" in expr
            or op.startswith("cond")
            or expr.get("field") not in flags
        ):
            raise ValueError("invalid input expression")
        if op in ("eq", "in", "notIn"):
            comparisons = [expr["value"]] if op == "eq" else expr["values"]
            if flags[expr["field"]]["kind"] == "duration" and any(
                not isinstance(v, str) or duration(v) != v for v in comparisons
            ):
                raise ValueError("expected canonical duration")
            if flags[expr["field"]]["kind"] == "duration_ms":
                for v in comparisons:
                    milliseconds(v)

    for rule in rules:
        for name in [
            *rule.get("targets", []),
            *([rule["field"]] if "field" in rule else []),
        ]:
            if flags is not None and name not in flags:
                raise ValueError(f"unknown flag {name}")
        if "when" in rule:
            check(rule["when"])
        kind = rule.get("type")
        if not kind:
            raise ValueError("missing rule type")
        if kind == "eitherOf":
            if not rule.get("branches"):
                raise ValueError("eitherOf rule requires branches")
            groups = rule["branches"].values()
        elif kind == "anyOf":
            if not rule.get("rules"):
                raise ValueError("anyOf rule requires operands")
            groups = [rule["rules"]]
        else:
            continue
        subjects = set()
        for group in groups:
            if not group:
                raise ValueError("empty rule branch")
            subjects.update(
                r.get("field") for r in group if flags is not None or "field" in r
            )
            validate_rules(group, flags=flags, conditions=conditions)
        if len(subjects) > 1:
            raise ValueError("mixed rule subjects")
