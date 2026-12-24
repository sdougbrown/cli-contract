import json
from io import StringIO

import pytest
from cli_contract import App, Command


def leaf(**kwargs):
    return Command(short="show", handle=lambda inv: "payload", **kwargs)


@pytest.mark.parametrize("value", [9223372036854, -9223372036854])
def test_ms_range(value):
    flag = dict(kind="duration_ms", default=value, usage="wait")
    app = App("demo", {"go": leaf(flags={"wait": flag})})
    assert app.run(["go", f"--wait={value}"]) == 0
    assert app.run(["go", f"--wait={value * 2}"]) == 2
    flag["default"] = value * 2
    with pytest.raises(ValueError):
        App("demo", {"go": leaf(flags={"wait": flag})})


@pytest.mark.parametrize(
    "options",
    [
        dict(
            input_rules=[{"type": "requires", "when": {"op": "truthy", "field": "x"}}],
            flags={"x": dict(kind="bool", usage="x", default=False)},
        ),
        dict(no_interspersed=True),
        dict(output=dict(mode="json", success_exit_codes=[0])),
        dict(
            availability=[
                {"type": "requires", "when": {"op": "cond", "condition": "ok"}}
            ]
        ),
    ],
)
def test_leaf_only(options):
    with pytest.raises(ValueError):
        App(
            "demo",
            {"store": Command(short="store", subcommands={"show": leaf()}, **options)},
            conditions={"ok": {"type": "boolean"}},
        )


def test_availability():
    def declare(expr):
        rule = dict(type="requires", when=dict(op="not", expr=expr))
        return App(
            "demo",
            {"show": leaf(availability=[rule])},
            conditions={"ok": {"type": "boolean"}},
        )

    declare(dict(op="cond", condition="ok"))
    with pytest.raises(ValueError):
        declare(dict(op="cond", condition="missing"))
    with pytest.raises(ValueError):
        declare(dict(op="truthy", field="ok"))


def test_flag_defaults_and_shadowing(capsys):
    flag = dict(kind="string", default="parent", usage="option")
    child = Command(
        short="run",
        flags={"x": dict(flag, default="child"), "help": flag},
        handle=lambda inv: inv.values,
    )
    group = Command(short="group", flags={"x": flag}, subcommands={"run": child})
    app = App("demo", {"group": group})
    assert app.run(["group", "run", "--help", "text"]) == 0
    assert json.loads(capsys.readouterr().out) == {"x": "child", "help": "text"}
    with pytest.raises(ValueError):
        App("demo", {"run": child}, common_flags={"x": flag})
    child.flags["x"] = dict(kind="integer", default=0, usage="x")
    with pytest.raises(ValueError):
        App("demo", {"group": group})


def test_duration_default_requires_string():
    flag = dict(kind="duration", default=0, usage="delay")
    with pytest.raises(ValueError, match="duration default"):
        App("demo", {"run": leaf(flags={"wait": flag})})


def test_integer_range():
    with pytest.raises(ValueError):
        App(
            "demo",
            {"run": leaf(flags={"x": dict(kind="integer", default=2**63, usage="x")})},
        )


@pytest.mark.parametrize(
    "rule", [{}, {"type": "eitherOf", "group": "g"}, {"type": "anyOf"}]
)
def test_incomplete_composite(rule):
    with pytest.raises(ValueError, match="rule"):
        App("demo", {"run": leaf(input_rules=[rule])})


def test_composite_subjects():
    flags = {k: dict(kind="bool", default=False, usage=k) for k in ["a", "b"]}
    gates = [
        dict(type="requires", field=k, when=dict(op="truthy", field=k)) for k in flags
    ]
    for rule in [
        dict(type="anyOf", rules=gates),
        dict(type="eitherOf", group="g", branches={"a": gates[:1], "b": gates[1:]}),
        dict(type="eitherOf", group="g", branches={"a": []}),
    ]:
        with pytest.raises(ValueError):
            App("demo", {"run": leaf(flags=flags, input_rules=[rule])})


def test_document_conventions():
    app = App("demo", {"run": leaf()}, conditions={})
    doc = app.schema_document()
    assert doc["signals"] == {"SIGINT": 130, "SIGTERM": 143}
    assert "conditions" not in doc and "common_flags" not in doc
    assert (
        "signals"
        not in App(
            "demo", {"run": leaf()}, handler_owned_signals=True
        ).schema_document()
    )
    with pytest.raises(ValueError):
        App("demo", {"run": leaf()}, signals={"SIGINT": 1})


@pytest.mark.parametrize("op", ["and", "or", "not", "eq", "in", "notIn"])
def test_missing_expression_operand(op):
    rule = dict(type="requires", when=dict(op=op, field="x"))
    with pytest.raises(ValueError, match="operand"):
        App(
            "demo",
            {
                "run": leaf(
                    flags={"x": dict(kind="bool", usage="x", default=False)},
                    input_rules=[rule],
                )
            },
        )


def test_rule_priority(capsys):
    flags = {key: dict(kind="bool", usage=key, default=False) for key in ["a", "b"]}
    rules = [
        dict(
            type="requires",
            field=key,
            when=dict(op="absent", field=key),
            reason="reject " + key,
        )
        for key in ["b", "a"]
    ]
    rules.append(
        dict(type="requires", when=dict(op="absent", field="b"), reason="global")
    )
    disables = dict(
        type="disables",
        targets=["b"],
        when=dict(op="present", field="b"),
        reason="disable b",
    )
    composite = dict(type="anyOf", rules=[rules[0]])
    for selected, reason in [
        (rules, "global"),
        (rules[:2], "reject a"),
        ([disables, rules[1]], "reject a"),
        ([composite, rules[1]], "reject a"),
        ([composite], "reject b"),
    ]:
        app = App("demo", {"run": leaf(flags=flags, input_rules=selected)})
        assert app.run(["run", "--b", "--a"]) == 2
        assert reason in capsys.readouterr().err


def test_bare_help(capsys):
    commands = {"run": leaf()}
    default = App("demo", commands)
    assert default.run([]) == 2
    assert "missing subcommand" in capsys.readouterr().err
    opted_in = App("demo", commands, bare_help=True)
    assert opted_in.schema_document() == default.schema_document()
    for app, argv in [(opted_in, []), (default, ["help"]), (default, ["--help"])]:
        assert app.run(argv) == 0
        out, err = capsys.readouterr()
        assert "Usage: demo" in out and not err


def test_streams(capsys):
    show = leaf(output=dict(mode="raw", success_exit_codes=[0]))
    app = App(
        "demo",
        {"store": Command(short="store", subcommands={"show": show})},
        version="1",
    )
    for args, expected in [
        (["help", "store", "show"], "Usage: demo store show"),
        (["--version"], "demo 1"),
        (["store", "show"], "payload"),
    ]:
        out, err = StringIO(), StringIO()
        assert app.run(args, stdout=out, stderr=err) == 0
        assert expected in out.getvalue() and not err.getvalue()
    out, err = StringIO(), StringIO()
    assert app.run(["bad"], stdout=out, stderr=err) == 2
    assert "unknown command" in err.getvalue() and "error" in out.getvalue()
    assert capsys.readouterr() == ("", "")
