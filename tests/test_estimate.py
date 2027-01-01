"""`--estimate` counts the calls and tokens of a run without sending anything."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from condorium import Rubric, llm
from condorium.cli import app
from condorium.estimate import estimate

ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


def _item(name: str) -> dict:
    return {"title": name, "text": (ROOT / f"examples/{name}.md").read_text()}


def test_the_recorded_run_falls_in_the_estimate():
    record = json.loads((ROOT / "showcase/results/local_compare.json").read_text())
    usage = record["result"]["usage"]
    result = estimate([(_item("pilot-a"), _item("pilot-b"))],
                      Rubric.load(ROOT / "examples/pilot-rubric.yaml"))
    assert result.calls[0] <= usage["calls"] <= result.calls[1]
    assert result.tokens[0] <= usage["total_tokens"] <= result.tokens[1]


@pytest.mark.parametrize("args, calls", [
    (["compare", "one plan", "another plan"], "3 to 5"),
    (["compare", "one plan", "another plan", "--brief", "At most 500 USD."], "4 to 6"),
    (["rank", "one plan", "another plan", "a third plan"], "9 to 15"),
])
def test_estimate_sends_nothing(monkeypatch, args, calls):
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: pytest.fail("a call was sent"))
    result = runner.invoke(app, [*args, "--estimate"])
    assert result.exit_code == 0 and result.stdout.startswith(f"{calls} model calls"), result.output


def test_a_long_text_and_a_limit_cost_more():
    rubric = Rubric.default()
    short, long = ({"title": "t", "text": "word " * count} for count in (10, 4000))
    other = {"title": "u", "text": "another plan"}
    base = estimate([(short, other)], rubric).tokens
    assert estimate([(long, other)], rubric).tokens[0] > base[0] + 3 * 4900
    assert estimate([(short, other)], rubric, "At most 500 USD.").tokens[1] > base[1]
