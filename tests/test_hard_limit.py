"""The two-reviewer rule on a hard limit, and the constraint typed in the web tab."""

import json

import pytest
from typer.testing import CliRunner

from condorium import llm
from condorium.cli import app
from condorium.ui import run_comparison

runner = CliRunner()
BRIEF = "The pilot must cost no more than 500 USD."
OVER, WITHIN = "The pilot costs 900 USD.", "The pilot costs 300 USD."
RUBRIC = {"name": "R", "criteria": [{"name": "cost", "description": "Check cost."}]}


@pytest.fixture
def committee(monkeypatch):
    """Every reviewer says tie; those in `flag` also find that OVER breaks the limit."""
    flag: set[str] = set()
    prompts: list[str] = []

    def complete(*, model, messages, timeout, **kwargs):
        system, user = messages[0]["content"], messages[1]["content"]
        prompts.append(user)
        if "at most five" in system:
            return json.dumps([{"quote": "no more than 500 USD", "kind": "max", "limit": 500,
                                "unit": "USD"}])
        role = next(r for r in ("Rubric Judge", "Skeptic", "Scientist") if f"the {r}" in system)
        over = "a" if user.find(OVER) < user.find(WITHIN) else "b"
        criteria = json.loads(user.split("Rubric: ", 1)[1].splitlines()[1])
        scores = {criterion["name"]: 3 for criterion in criteria}
        return json.dumps({
            "preferred": "tie", "confidence": 3, "scores": {side: scores for side in "ab"},
            "evidence": [{"proposal": over, "quote": OVER}],
            "checks": [[0, over, 900, OVER, "too expensive"]] if role in flag else [],
        })

    monkeypatch.setattr(llm, "_completion", complete)
    return flag, prompts


@pytest.mark.parametrize("flagged, first, second, winner", [
    ({"Rubric Judge", "Skeptic"}, OVER, WITHIN, "b"),
    ({"Rubric Judge", "Skeptic"}, WITHIN, OVER, "a"),
    ({"Skeptic", "Scientist"}, OVER, WITHIN, "b"),
    ({"Skeptic"}, OVER, WITHIN, "tie"),
])
def test_two_reviewers_finding_a_broken_limit_decide(committee, flagged, first, second, winner):
    committee[0].update(flagged)
    result = runner.invoke(app, ["compare", first, second, "--brief", BRIEF, "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["winner"] == winner


def test_the_constraint_typed_in_the_web_tab_reaches_the_reviewers(committee):
    flag, prompts = committee
    flag.update({"Rubric Judge", "Skeptic"})
    output = run_comparison(OVER, WITHIN, json.dumps(RUBRIC), BRIEF)
    assert "Winner: Proposal B" in output
    assert len(prompts) == 4 and all(BRIEF in prompt for prompt in prompts)
