"""The two-reviewer rule on a hard limit, and the constraint typed in the web tab."""

import json

import pytest
from typer.testing import CliRunner

from condorium import llm
from condorium.cli import app
from condorium.compare import Requirement, _normalize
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


@pytest.mark.parametrize("claimed, marked", [(900, False), (99_999, True)])
def test_a_number_that_the_quote_does_not_state_is_marked_as_unchecked(claimed, marked):
    review = json.dumps({"preferred": "tie", "confidence": 3, "scores": {"a": [3], "b": [3]},
                         "evidence": [{"proposal": "a", "quote": OVER}],
                         "checks": [[0, "a", claimed, OVER, "too expensive"]]})
    a, b = ({"title": "Untitled", "text": text} for text in (OVER, WITHIN))
    result = _normalize("judge", review, a, b, RUBRIC,
                        (Requirement("no more than 500 USD", "max", 500, "USD"),))
    assert ("not checked" in result.violations[0].reason) is marked


@pytest.mark.parametrize("quote, vote", [("e", None), ("The", None), ("pilot", "a"), ("900", "a")])
def test_a_letter_or_a_short_word_is_not_a_reason(quote, vote):
    review = json.dumps({"preferred": "a", "confidence": 3, "scores": {"a": [3], "b": [3]},
                         "evidence": [{"proposal": "a", "quote": quote}]})
    a, b = ({"title": "Untitled", "text": text} for text in (OVER, WITHIN))
    assert _normalize("judge", review, a, b, RUBRIC).preferred == vote


def test_the_constraint_typed_in_the_web_tab_reaches_the_reviewers(committee):
    flag, prompts = committee
    flag.update({"Rubric Judge", "Skeptic"})
    output = run_comparison(OVER, WITHIN, json.dumps(RUBRIC), BRIEF)
    assert "Winner: Proposal B" in output
    assert len(prompts) == 4 and all(BRIEF in prompt for prompt in prompts)
