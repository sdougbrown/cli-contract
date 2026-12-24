from __future__ import annotations
import json
import sys
import signal
from copy import deepcopy
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Callable
from jsonschema import Draft7Validator
from .values import UsageError, parse, violations, validate_rules, milliseconds, integer

_schema = files(__package__).joinpath("schema.json")
if not _schema.is_file() and Path(__file__).parents[1].name == "src":
    _schema = Path(__file__).parents[3] / "spec/cli-contract.schema.json"
_validator = Draft7Validator(json.loads(_schema.read_text(encoding="utf-8")))


@dataclass
class Invocation:
    path: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)
    values: dict = field(default_factory=dict)
    supplied: dict[str, bool] = field(default_factory=dict)


@dataclass(kw_only=True)
class Command:
    short: str
    handle: Callable[[Invocation], object] | None = None
    long: str = ""
    flags: dict = field(default_factory=dict)
    positionals: list = field(default_factory=list)
    no_interspersed: bool = False
    input_rules: list = field(default_factory=list)
    availability: list = field(default_factory=list)
    subcommands: dict[str, Command] = field(default_factory=dict)
    output: dict | None = None

    def document(self, name, inherited, conditions, common):
        if self.subcommands and (
            self.input_rules
            or self.availability
            or self.output is not None
            or self.no_interspersed
        ):
            raise ValueError("rules, output and no_interspersed require a leaf command")
        if bool(self.subcommands) == (self.handle is not None) or (
            self.subcommands and self.positionals
        ):
            raise ValueError("choose a handler or subcommands")
        for key in self.flags.keys() & inherited.keys():
            if key in common or self.flags[key].get("kind") != inherited[key].get(
                "kind"
            ):
                raise ValueError(f"invalid flag shadow: {key}")
        flags = inherited | self.flags
        shorts = ([] if "help" in flags else ["h"]) + [
            f["short"] for f in flags.values() if "short" in f
        ]
        if len(set(shorts)) != len(shorts):
            raise ValueError("duplicate shorthand or reserved help flag")
        for f in flags.values():
            if f["kind"] == "duration":
                if not isinstance(f.get("default"), str):
                    raise UsageError("duration default must be a string")
                f["default"] = parse("duration", f["default"])
            elif f["kind"] == "duration_ms":
                f["default"] = milliseconds(f["default"])
            elif f["kind"] == "integer":
                f["default"] = integer(f["default"])
        validate_rules(self.input_rules, flags=flags)
        validate_rules(self.availability, conditions=conditions)
        use = [name]
        optional = False
        for i, p in enumerate(self.positionals):
            if (p.get("variadic") and i < len(self.positionals) - 1) or (
                optional and p.get("required")
            ):
                raise ValueError("invalid positional order")
            optional = not p.get("required")
            label = p["name"] + ("..." if p.get("variadic") else "")
            use.append(f"[{label}]" if optional else f"<{label}>")
        doc = dict(
            short=self.short,
            use=" ".join(use),
            url_positional=len(self.positionals) == 1
            and bool(self.positionals[0].get("required")),
        )
        for key, value in vars(self).items():
            if key not in ("handle", "subcommands") and value:
                doc[key] = value
        if self.subcommands:
            doc["subcommands"] = {
                n: c.document(n, flags, conditions, common)
                for n, c in self.subcommands.items()
            }
        return doc


def _flag(token, tokens, flags, inv):
    name, sep, value = token.removeprefix("-").removeprefix("-").partition("=")
    if "help" not in flags:
        flags = {**flags, "help": {"short": "h", "kind": "bool"}}
    shorts = {f["short"]: n for n, f in flags.items() if "short" in f}

    def shorthand():
        for letter in name:
            if letter not in shorts:
                return False
            if flags[shorts[letter]]["kind"] != "bool":
                return True
        return True

    if token.startswith("--") or (name in flags and not shorthand()):
        names = [name]
    else:
        names = []
        for i, key in enumerate(name):
            if key not in shorts:
                raise UsageError(f"unknown flag {token}")
            names.append(shorts[key])
            if flags[names[-1]]["kind"] != "bool":
                if name[i + 1 :]:
                    value = name[i + 1 :] + sep + value
                    sep = "="
                break
    if not names:
        raise UsageError(f"unknown flag {token}")
    for i, key in enumerate(names):
        if key not in flags:
            raise UsageError(f"unknown flag {token}")
        kind = flags[key]["kind"]
        raw = (
            value
            if sep and i == len(names) - 1
            else "true"
            if kind == "bool"
            else next(tokens, None)
        )
        if raw is None:
            raise UsageError(f"missing value for {key}")
        parsed = parse(kind, raw)
        if kind == "repeat":
            parsed = [*inv.values.get(key, []), parsed]
        inv.values[key] = parsed
        inv.supplied[key] = True


def _dispatch(root, version, argv, inv, stdout, bare_help):
    cmd = root
    flags = root.flags.copy()
    tokens = iter(argv)
    topic = False
    for token in tokens:
        if topic:
            if token not in cmd.subcommands:
                raise UsageError("unknown help topic")
        elif token == "--version" and version and cmd is root:
            return None
        elif token == "--":
            inv.args.extend(tokens)
            break
        elif token.startswith("-") and token != "-":
            _flag(token, tokens, flags, inv)
            if inv.values.get("help") is True:
                topic = True
                break
            continue
        elif token == "help" and cmd is root:
            topic = True
            continue
        elif not cmd.subcommands:
            inv.args.append(token)
            if cmd.no_interspersed:
                inv.args.extend(tokens)
                break
            continue
        elif token not in cmd.subcommands:
            raise UsageError(f"unknown command {token}")
        inv.path.append(token)
        cmd = cmd.subcommands[token]
        flags.update(cmd.flags)
    if cmd is root and not topic and not bare_help:
        raise UsageError("missing subcommand")
    if topic or (cmd is root and not inv.args):
        lines = [
            cmd.long or cmd.short,
            *[f"{n}  {c.short}" for n, c in cmd.subcommands.items()],
            *[f"--{n}  {f['usage']}" for n, f in flags.items()],
        ]
        print(
            "Usage:",
            root.short,
            *inv.path,
            *(p["name"] for p in cmd.positionals),
            file=stdout,
        )
        print("\n".join(lines), file=stdout)
        return 0
    if cmd.subcommands:
        raise UsageError("requires a subcommand: " + ", ".join(cmd.subcommands))
    ps = cmd.positionals
    if len(inv.args) < sum(bool(p.get("required")) for p in ps) or (
        len(inv.args) > len(ps) and not (ps and ps[-1].get("variadic"))
    ):
        raise UsageError("wrong number of arguments")
    for name, f in flags.items():
        if f.get("required") and name not in inv.supplied:
            raise UsageError(f"missing --{name}")
    failures = {}
    for rule in cmd.input_rules:
        for key, message in violations(rule, inv.values):
            failures.setdefault(key, message)
    if failures:
        for key in (None, *root.flags, *cmd.flags, *flags):
            if key in failures:
                raise UsageError(failures[key])
    for name, f in flags.items():
        if name not in inv.values:
            inv.values[name] = (
                parse("duration", f["default"])
                if f["kind"] == "duration"
                else deepcopy(f["default"])
            )
    return cmd


def _adapter(result, error):
    if error is None:
        return 0, result
    return (2 if isinstance(error, UsageError) else 1), {"error": str(error)}


class _Signal(BaseException):
    pass


_SIGNALS = (signal.SIGINT, signal.SIGTERM)


def _interrupt(number, frame):
    raise _Signal(128 + number)


class App:
    def __init__(
        self,
        name,
        commands,
        *,
        version="",
        common_flags=None,
        bare_help=False,
        handler_owned_signals=False,
        **metadata,
    ):
        self._root = Command(
            short=name,
            subcommands=deepcopy(commands),
            flags=deepcopy(common_flags or {}),
        )
        self._version = version
        self._bare_help = bare_help
        self._owned = handler_owned_signals
        if "signals" in metadata:
            raise ValueError("signal codes are library-owned")
        if metadata.get("conditions") == {}:
            metadata.pop("conditions")
        self._doc = dict(
            metadata,
            schema="cli-contract/cli-schema/v1",
            name=name,
            commands={
                n: c.document(
                    n,
                    self._root.flags,
                    metadata.get("conditions", {}),
                    self._root.flags.keys(),
                )
                for n, c in self._root.subcommands.items()
            },
        )
        if self._root.flags:
            self._doc["common_flags"] = self._root.flags
        if version:
            self._doc["version"] = version
        if handler_owned_signals:
            self._doc["handler_owned_signals"] = True
        else:
            self._doc["signals"] = {sig.name: 128 + sig for sig in _SIGNALS}
        _validator.validate(self._doc)

    def schema_document(self):
        return deepcopy(self._doc)

    def run(self, argv=None, *, adapter=_adapter, stdout=None, stderr=None):
        previous = {}
        try:
            if not self._owned:
                for sig in _SIGNALS:
                    previous[sig] = signal.signal(sig, _interrupt)
            return self._run(
                sys.argv[1:] if argv is None else argv,
                adapter,
                sys.stdout if stdout is None else stdout,
                sys.stderr if stderr is None else stderr,
            )
        except _Signal as sig:
            return sig.args[0]
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)

    def _run(self, argv, adapter, stdout, stderr):
        inv = Invocation()
        result = error = None
        try:
            cmd = _dispatch(
                self._root, self._version, argv, inv, stdout, self._bare_help
            )
            if cmd is None:
                print(self._root.short, self._version, file=stdout)
                return 0
            if cmd == 0:
                return 0
            result = cmd.handle(inv)
        except Exception as exc:
            error = exc
            path = " ".join(inv.path)
            prefix = (
                path + (" " if str(exc).startswith("requires a subcommand:") else ": ")
                if path
                else ""
            )
            print(prefix + str(exc), file=stderr)
        cmd = self._root
        for name in inv.path:
            cmd = cmd.subcommands[name]
        code, value = adapter(result, error)
        mode = (cmd.output or {}).get("mode", "json")
        try:
            if mode == "json":
                print(json.dumps(value, allow_nan=False), file=stdout)
            elif mode == "raw":
                print(str(error) if error else value, end="", file=stdout)
        except (TypeError, ValueError, OSError, RecursionError) as exc:
            print(f"cannot write {mode.upper()} output: {exc}", file=stderr)
            return 1
        return code
