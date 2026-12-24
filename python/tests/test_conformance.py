import json
import signal
from pathlib import Path
import pytest
from jsonschema import Draft7Validator
from cli_contract import App, Command

SPEC = Path(__file__).resolve().parents[2] / "spec"


def load(path):
    return json.loads((SPEC / path).read_text())


def cases():
    index = load("index.json")
    assert index["fixtureVersion"] == 1
    for entry in index["fixtures"]:
        fixture = load(entry["path"])
        Draft7Validator(load("cli-contract.schema.json")).validate(fixture["document"])
        for case in fixture["cases"]:
            yield pytest.param(
                fixture["document"], case, id=entry["id"] + "/" + case["id"]
            )


def stream(value, want):
    match want["class"]:
        case "empty":
            assert not value
        case "non-empty":
            assert value
        case "prefix":
            assert value.startswith(want["text"])
        case "plain-text":
            assert value.strip()
            with pytest.raises(ValueError):
                json.loads(value)
        case "json-value":
            json.loads(value)
        case "json-matches":
            actual = json.loads(value)
            for part in want["pointer"].split("/")[1:]:
                actual = (
                    actual[int(part)]
                    if isinstance(actual, list)
                    else actual[part.replace("~1", "/").replace("~0", "~")]
                )
            assert actual == want["equals"] and type(actual) == type(want["equals"])
            return
        case _:
            pytest.fail(str(want))
    if "equals" in want:
        assert value == want["equals"]


@pytest.mark.parametrize("doc,case", list(cases()))
def test_conformance(doc, case, capsys):
    sig = getattr(signal, case["signal"]) if "signal" in case else None

    def echo(inv):
        if sig:
            signal.raise_signal(sig)
        return dict(
            args=inv.args,
            path=inv.path,
            supplied=inv.supplied,
            flags={k: v for k, v in inv.values.items() if type(v) == str},
            bools={k: v for k, v in inv.values.items() if type(v) == bool},
            ints={k: v for k, v in inv.values.items() if type(v) == int},
        )

    def build(data):
        fields = {
            k: v
            for k, v in data.items()
            if k not in ("use", "url_positional", "subcommands")
        }
        if "subcommands" in data:
            return Command(
                **fields,
                subcommands={k: build(v) for k, v in data["subcommands"].items()},
            )
        return Command(
            **fields,
            handle=echo
            if data["output"]["mode"] == "json"
            else lambda _: "fixture raw output\n",
        )

    app = App(
        commands={k: build(v) for k, v in doc["commands"].items()},
        **{k: v for k, v in doc.items() if k not in ("schema", "commands", "signals")},
    )
    expected = doc.copy()
    if not expected.get("handler_owned_signals"):
        expected.setdefault("signals", {"SIGINT": 130, "SIGTERM": 143})
    if expected.get("common_flags") == {}:
        expected.pop("common_flags")
    assert app.schema_document() == expected
    if sig:
        previous = signal.signal(sig, lambda *_: None)
    try:
        code = app.run(case["argv"])
    finally:
        if sig:
            signal.signal(sig, previous)
    out, err = capsys.readouterr()
    want = case["expect"]
    assert code == want["exit"]
    if "stdout" in want:
        stream(out, want["stdout"])
    if "stderr" in want:
        stream(err, want["stderr"])
