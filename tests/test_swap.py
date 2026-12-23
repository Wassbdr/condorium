"""Swapping the two proposals sends the same requests, whatever the way in."""

import json

import pytest
from typer.testing import CliRunner

from condorium import Rubric, llm
from condorium import compare as compare_items
from condorium.cli import app
from condorium.ui import run_comparison

runner = CliRunner()
ONE, TWO = "Reuse the old monitors.", "Buy new monitors."
RUBRIC = {"name": "R", "criteria": [{"name": "cost", "description": "Check cost."}]}
SCORES = {side: {"cost": 3, **{c["name"]: 3 for c in Rubric.default().criteria}} for side in "ab"}


@pytest.fixture
def requests(monkeypatch):
    """One vote each way and a tie: no majority, so the debate requests are sent too."""
    sent: list[tuple[str, str]] = []

    def complete(*, model, messages, timeout, **kwargs):
        system, user = messages[0]["content"], messages[1]["content"]
        sent.append((system, user))
        first = user.find("Reuse the old")
        reuse = "a" if 0 <= first < user.find("Buy new") else "b"
        buy = "b" if reuse == "a" else "a"
        slot = buy if "You are the Skeptic" in system else reuse
        vote = "tie" if "You are the Scientist" in system else slot
        quote = "Reuse the old" if slot == reuse else "Buy new"
        return json.dumps({"preferred": vote, "confidence": 3,
                           "scores": SCORES,
                           "evidence": [{"proposal": slot, "quote": quote}]})

    monkeypatch.setattr(llm, "_completion", complete)
    return sent


def _sent(requests, run, first, second):
    requests.clear()
    run(first, second)
    return sorted(requests)


def _cli(*args):
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, result.output


def _batch(tmp_path):
    def run(first, second):
        path = tmp_path / "pairs.jsonl"
        path.write_text(json.dumps({"a": first, "b": second}) + "\n")
        _cli("compare", "--batch", str(path))
    return run


@pytest.mark.parametrize("way", ["api", "quoted", "batch", "ui", "rank"])
def test_swapping_sends_the_same_requests(requests, tmp_path, way):
    run = {
        "api": lambda a, b: compare_items(a, b, Rubric.from_dict(RUBRIC)),
        "quoted": lambda a, b: _cli("compare", a, b),
        "batch": _batch(tmp_path),
        "ui": lambda a, b: run_comparison(a, b, json.dumps(RUBRIC)),
        "rank": lambda a, b: _cli("rank", a, b),
    }[way]
    forward = _sent(requests, run, ONE, TWO)
    assert len(forward) == 5  # three blind reviews and two debate turns
    assert _sent(requests, run, TWO, ONE) == forward


def test_identical_texts_send_nothing(requests):
    result = runner.invoke(app, ["compare", ONE, ONE])
    assert result.exit_code == 1 and "have the same text" in result.stderr, result.output
    assert not requests


@pytest.mark.parametrize("command", ["compare", "rank"])
def test_same_file_name_in_two_folders_swaps(requests, tmp_path, command):
    paths = []
    for folder, text in (("one", ONE), ("two", TWO)):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "plan.md").write_text(text)
        paths.append(str(tmp_path / folder / "plan.md"))

    def run(first, second):
        _cli(command, first, second)

    forward = _sent(requests, run, *paths)
    assert forward and _sent(requests, run, *paths[::-1]) == forward


def test_the_placeholder_title_is_not_evidence(monkeypatch):
    reply = json.dumps({"preferred": "a", "confidence": 3,
                        "scores": SCORES,
                        "evidence": [{"proposal": "a", "quote": "Untitled"}]})
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: reply)
    result = compare_items(ONE, TWO, Rubric.from_dict(RUBRIC))
    assert all(not review.evidence and review.preferred is None for review in result.initial)
