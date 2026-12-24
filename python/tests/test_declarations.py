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
