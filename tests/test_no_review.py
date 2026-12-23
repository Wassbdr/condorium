"""A verdict needs a reviewer: none usable is an error, one usable is said."""

import json

import pytest
from typer.testing import CliRunner

from condorium import Rubric, llm
from condorium import compare as compare_items
from condorium.cli import app
from condorium.ui import run_comparison

runner = CliRunner()
RUBRIC = {"name": "R", "criteria": [{"name": "cost", "description": "Check cost."}]}


@pytest.fixture
def reviewers(monkeypatch):
    """The roles named in `usable` prefer "good"; the others quote nothing real.

    A pair with "zebra" in it gets no usable review at all.
    """
    usable = {"judge", "skeptic", "scientist"}

    def complete(*, model, messages, timeout, **kwargs):
        system, user = messages[0]["content"], messages[1]["content"]
        role = next((r for r in ("skeptic", "scientist") if r in system[:80].lower()), "judge")
        body = user.split("Proposal A\n", 1)[1]
        first, second = body.split("Proposal B\n", 1)
        slot = "a" if "good" in first else "b"
        quote = "good" if role in usable and "zebra" not in user else "never written"
        criteria = json.loads(user.split("Rubric: ", 1)[1].splitlines()[1])
        scores = {criterion["name"]: 3 for criterion in criteria}
        return json.dumps({"preferred": slot, "confidence": 4,
                           "scores": {side: scores for side in "ab"},
                           "evidence": [{"proposal": slot, "quote": quote}]})

    monkeypatch.setattr(llm, "_completion", complete)
    return usable


def test_no_usable_review_is_an_error_not_a_tie(reviewers):
    reviewers.clear()
    result = runner.invoke(app, ["compare", "good plan", "other plan"])
    assert result.exit_code == 1 and result.stdout == ""
    assert "no usable review" in result.stderr and len(result.stderr.splitlines()) == 1
    result = runner.invoke(app, ["compare", "good plan", "other plan", "--json"])
    data = json.loads(result.stdout)
    assert result.exit_code == 1
    assert (data["winner"], data["status"], data["usable_reviewers"]) == (
        None, "no_usable_review", 0)
    assert "no usable review" in run_comparison("good plan", "other plan", json.dumps(RUBRIC))
    assert compare_items("good plan", "other plan", Rubric.from_dict(RUBRIC)).winner is None


def test_one_usable_reviewer_is_said_next_to_the_winner(reviewers):
    reviewers.intersection_update({"skeptic"})
    result = runner.invoke(app, ["compare", "good plan", "other plan"])
    assert result.exit_code == 0, result.output
    assert "Winner: Proposal A (only 1 of 3 reviewers gave a usable vote)" in result.stdout
    ranked = runner.invoke(app, ["rank", "good plan", "other plan"])
    assert "Proposal 1 wins (only 1 of 3 reviewers gave a usable vote)" in ranked.stdout
    reviewers.add("judge")
    result = runner.invoke(app, ["compare", "good plan", "other plan", "--json"])
    assert json.loads(result.stdout)["status"] == "ok"
    assert "only" not in runner.invoke(app, ["compare", "good plan", "other plan"]).stdout


def test_batch_keeps_the_other_pairs(reviewers, tmp_path):
    path = tmp_path / "pairs.jsonl"
    path.write_text("".join(json.dumps({"id": i, "a": f"good {i}", "b": f"other {i}"}) + "\n"
                            for i in ("one", "zebra", "three")))
    result = runner.invoke(app, ["compare", "--batch", str(path)])
    assert result.exit_code == 1
    assert result.stdout.count("Winner: Proposal A") == 2 and "Tie" not in result.stdout
    assert "pair zebra: no usable review" in result.stderr
    result = runner.invoke(app, ["compare", "--batch", str(path), "--json"])
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row["winner"] for row in rows] == ["a", None, "a"] and result.exit_code == 1


def test_rank_keeps_the_other_duels_and_gives_no_ranking(reviewers):
    texts = ["good plan", "zebra one", "zebra two"]
    result = runner.invoke(app, ["rank", *texts])
    assert result.exit_code == 1
    assert "no usable review" in result.stderr and "tie" not in result.stdout.split("Duels")[1]
    assert "No ranking: 3 of 3 duels had no usable review." in result.stdout
    result = runner.invoke(app, ["rank", "good plan", "other plan", "zebra plan", "--json"])
    data = json.loads(result.stdout)
    assert result.exit_code == 1 and (data["complete"], data["ranking"]) == (False, None)
    assert [d["status"] for d in data["duels"]] == [
        "ok", "no_usable_review", "no_usable_review"]


@pytest.mark.parametrize("command", [["eval", "an idea", "--no-interview"], ["generate"],
                                     ["tournament"]])
def test_a_mode_without_reviewers_is_refused(mock_llm, command):
    result = runner.invoke(app, [*command, "--mode", "nonsense"])
    assert result.exit_code == 1 and not mock_llm.calls
    assert "no reviewer" in result.stderr and "general, hackathon" in result.stderr
