"""Ranking by pairs: order, ties, cycles, call ceiling and bad inputs, with a fake model."""

import json
import re

import pytest
from typer.testing import CliRunner

from condorium import llm
from condorium.cli import app

runner = CliRunner()


@pytest.fixture
def judge(monkeypatch):
    """Every reviewer prefers the winner of `beats`, or says tie."""
    beats: set[tuple[str, str]] = set()
    calls: list[str] = []

    def complete(*, model, messages, timeout, **kwargs):
        user = messages[1]["content"]
        calls.append(user)
        found = re.findall(r"Plan (\w+) text", user)
        first, second = found[0], found[-1]
        side = "a" if (first, second) in beats else "b" if (second, first) in beats else "tie"
        quoted = second if side == "b" else first
        return json.dumps({"preferred": side, "confidence": 4,
                           "scores": {s: {"cost": 3} for s in "ab"},
                           "evidence": [{"proposal": "b" if side == "b" else "a",
                                         "quote": f"Plan {quoted} text"}]})

    monkeypatch.setattr(llm, "_completion", complete)
    return beats, calls


@pytest.fixture
def plans(tmp_path):
    rubric = tmp_path / "rubric.yaml"
    rubric.write_text("name: R\ncriteria:\n  - name: cost\n    description: Cost.\n")
    paths = []
    for name in ("x", "y", "z"):
        path = tmp_path / f"{name}.md"
        path.write_text(f"Plan {name} text")
        paths.append(str(path))
    return paths, ["--rubric", str(rubric)]


def _run(paths, options):
    result = runner.invoke(app, ["rank", *paths, *options, "--json"])
    return result, json.loads(result.stdout) if result.stdout.startswith("{") else None


def test_order_and_quotes(judge, plans):
    judge[0].update({("y", "x"), ("y", "z"), ("z", "x")})
    paths, options = plans
    result, data = _run(paths, options)
    assert result.exit_code == 0, result.output
    assert [(r["name"], r["rank"], r["points"]) for r in data["ranking"]] == [
        ("y", 1, 2), ("z", 2, 1), ("x", 3, 0)]
    assert data["cycles"] == [] and "not measured" in data["note"]
    assert ["y", "Plan y text"] in data["duels"][0]["quotes"]
    assert data["usage"]["calls_sent"] == len(judge[1]) == 9
    assert "3 duels, at most 15 model calls" in result.stderr
    text = runner.invoke(app, ["rank", *paths, *options]).stdout
    assert "1. y: 2 of 2" in text and 'y: "Plan y text"' in text
    assert "not measured" in text and "Calls sent: 9" in text


def test_ties_are_shown_as_ties(judge, plans):
    result, data = _run(*plans)
    assert [(r["rank"], r["points"], r["tied"]) for r in data["ranking"]] == [(1, 1, True)] * 3
    assert all(d["winner"] is None for d in data["duels"])


def test_a_cycle_is_reported(judge, plans):
    judge[0].update({("x", "y"), ("y", "z"), ("z", "x")})
    paths, options = plans
    output = runner.invoke(app, ["rank", *paths, *options])
    assert output.exit_code == 0, output.output
    assert "Cycle: " in output.stdout and "x beat y" in output.stdout
    assert "z beat x" in output.stdout and output.stdout.count("(tied)") == 3


def test_the_ceiling_keeps_finished_duels(judge, plans):
    paths, options = plans
    result, data = _run(paths, [*options, "--max-calls", "4"])
    assert result.exit_code == 1
    assert len(judge[1]) == 4
    assert (data["complete"], data["finished_duels"], data["ranking"]) == (False, 1, None)
    assert "call limit of 4" in result.stderr


def test_compare_has_a_ceiling_and_shows_its_cost(judge, plans):
    paths, options = plans
    ok = runner.invoke(app, ["compare", *paths[:2], *options])
    assert "Model calls: 3, tokens: " in ok.stdout
    stopped = runner.invoke(app, ["compare", *paths[:2], *options, "--max-calls", "2"])
    assert stopped.exit_code == 1 and "call limit of 2" in stopped.stderr


def test_compare_with_three_items_points_to_rank(judge, plans):
    paths, options = plans
    result = runner.invoke(app, ["compare", *paths, *options])
    assert result.exit_code == 1 and "panel rank" in result.stderr and not judge[1]


def test_bad_inputs_send_nothing(judge, plans, tmp_path):
    paths, options = plans
    for values, message in [
        (paths[:1], "at least two"),
        ([paths[0], paths[0], paths[1]], "same text"),
    ]:
        result = runner.invoke(app, ["rank", *values, *options])
        assert result.exit_code == 1 and message in result.stderr
    assert not judge[1]


def test_same_file_name_in_two_folders(judge, plans, tmp_path):
    paths, options = plans
    other = tmp_path / "other"
    other.mkdir()
    (other / "x.md").write_text("Plan w text")
    result, data = _run([*paths, str(other / "x.md")], options)
    assert result.exit_code == 0, result.output
    names = [r["name"] for r in data["ranking"]]
    assert len(set(names)) == 4 and str(other / "x") in names
