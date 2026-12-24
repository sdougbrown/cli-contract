import json
import pytest
from cli_contract import App, Command


def wait(kind, value):
    return App(
        "demo",
        {
            "run": Command(
                short="wait",
                handle=lambda inv: inv.values["wait"],
                flags={
                    "wait": dict(
                        kind=kind,
                        usage="delay",
                        default="0s" if kind == "duration" else 0,
                    )
                },
                input_rules=[
                    dict(
                        type="requires",
                        when=dict(op="eq", field="wait", value=value),
                        reason="wrong delay",
                    )
                ],
            )
        },
    )


def test_rule_before_defaults(capsys):
    app = wait("duration", "1m30s")
    assert app.run(["run"]) == 2
    assert "wrong delay" in capsys.readouterr().err
    assert app.run(["run", "--wait", "90s"]) == 0
    assert capsys.readouterr().out == '"1m30s"\n'
    assert app.run(["run", "--wait", "invalid"]) == 2


def test_milliseconds():
    with pytest.raises(ValueError):
        wait("duration_ms", 1.5)
    with pytest.raises(ValueError):
        wait("duration_ms", 9223372036855)
    app = wait("duration_ms", 1500.0)
    assert app.run(["run", "--wait=1500"]) == 0
    assert app.run(["run", "--wait=1.5s"]) == 2


def test_shorthand_precedes_long_flag(capsys):
    flags = {
        "verbose": dict(kind="bool", short="v", default=False, usage="verbose"),
        "brief": dict(kind="bool", short="b", default=False, usage="brief"),
        "vb": dict(kind="bool", default=False, usage="other"),
    }
    app = App(
        "demo",
        {"run": Command(short="run", flags=flags, handle=lambda inv: inv.supplied)},
    )
    assert app.run(["run", "-vb"]) == 0
    assert json.loads(capsys.readouterr().out) == {"verbose": True, "brief": True}


@pytest.mark.parametrize("op,expected", [("eq", 2), ("in", 2), ("notIn", 0)])
@pytest.mark.parametrize(
    "kind,raw,other",
    [("bool", "true", 1), ("bool", "false", 0), ("integer", "1", True)],
)
def test_bool_is_not_number(op, expected, kind, raw, other):
    when = dict(
        op=op, field="x", **({"value": other} if op == "eq" else {"values": [other]})
    )
    command = Command(
        short="run",
        flags={"x": dict(kind=kind, usage="x", default=False if kind == "bool" else 0)},
        input_rules=[dict(type="requires", when=when)],
        handle=lambda inv: inv.values["x"],
    )
    assert App("demo", {"run": command}).run(["run", "--x=" + raw]) == expected


def test_bare_zero_duration():
    assert wait("duration", "0s").run(["run", "--wait", "0"]) == 0


@pytest.mark.parametrize("value", [float("nan"), {1}])
def test_invalid_json_output(value, capsys):
    app = App("demo", {"run": Command(short="run", handle=lambda inv: value)})
    assert app.run(["run"]) == 1
    out, err = capsys.readouterr()
    assert not out and "JSON" in err


def test_noncanonical_comparison():
    with pytest.raises(ValueError):
        wait("duration", "90s")


def test_help_and_short_long_names(capsys):
    flags = {
        "x": dict(kind="bool", usage="x", default=False),
        "verbose": dict(kind="bool", short="v", usage="verbose", default=False),
    }
    app = App(
        "demo",
        {"run": Command(short="run", flags=flags, handle=lambda inv: inv.values["x"])},
    )
    assert app.run(["run", "-x"]) == 0
    assert capsys.readouterr().out == "true\n"
    for token in ["-help", "-vh"]:
        assert app.run(["run", token]) == 0
        assert "Usage:" in capsys.readouterr().out
