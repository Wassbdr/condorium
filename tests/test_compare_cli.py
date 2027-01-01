import json

import pytest
from typer.testing import CliRunner

from condorium import Rubric, llm
from condorium import compare as compare_items
from condorium.cli import app
from condorium.ui import run_comparison

runner = CliRunner()
RUBRIC = {"name": "Delivery", "criteria": [{"name": "cost", "description": "Check cost."}]}


@pytest.fixture(autouse=True)
def fake_reviews(monkeypatch):
    def complete(*, model, messages, timeout, **kwargs):
        user = messages[1]["content"]
        if "at most five" in messages[0]["content"]:
            assert user.startswith("Brief:\nThe pilot must cost no more than $500.")
            return '[{"quote":"no more than $500","kind":"max","limit":500,"unit":"USD"}]'
        criteria = json.loads(user.split("Rubric: ", 1)[1].splitlines()[1])
        slot = "a" if "Reuse existing equipment." in user.split("Proposal B\n", 1)[0] else "b"
        return json.dumps({
            "preferred": slot, "confidence": 4,
            "scores": {side: {criterion["name"]: 4 for criterion in criteria} for side in ("a", "b")},
            "violations": [],
            "evidence": [{"proposal": slot, "quote": "Reuse existing equipment."},
                         {"proposal": "a", "quote": "A fabricated claim."}],
        })

    monkeypatch.setattr(llm, "_completion", complete)


def test_compare_text_and_files(tmp_path):
    rubric = tmp_path / "rubric.yaml"
    rubric.write_text("name: Delivery\ncriteria:\n  - name: cost\n    description: Check cost.\n")
    a = tmp_path / "small.md"
    a.write_text("Reuse existing equipment.")
    output = runner.invoke(app, ["compare", str(a), "Buy new equipment.", "--rubric", str(rubric)])
    assert output.exit_code == 0, output.output
    assert "Winner: Proposal A" in output.stdout
    assert "Debate: no" in output.stdout
    assert 'Proposal A: "Reuse existing equipment."' in output.stdout
    assert "fabricated" not in output.stdout
    for role in ("scientist", "skeptic", "judge"):
        assert f"{role}: a" in output.stdout


def test_compare_batch_json(tmp_path):
    batch = tmp_path / "pairs.jsonl"
    batch.write_text(json.dumps({"a": "Reuse existing equipment.", "b": "Buy new equipment.",
                                 "id": "pilot"}) + "\n\n")
    output = runner.invoke(app, ["compare", "--batch", str(batch), "--json"])
    assert output.exit_code == 0, output.output
    row = json.loads(output.stdout)
    assert (row["id"], row["winner"], row["debated"]) == ("pilot", "a", False)
    assert row["initial"][0]["evidence"] == [{"proposal": "a", "quote": "Reuse existing equipment."}]


def test_compare_long_inline_text():
    output = runner.invoke(app, ["compare", "Reuse existing equipment. " * 30, "Buy new."])
    assert output.exit_code == 0, output.output
    assert "Winner: Proposal A" in output.stdout


def test_compare_brief_option_and_ui_field():
    brief = "The pilot must cost no more than $500."
    output = runner.invoke(app, ["compare", "Reuse existing equipment.", "Buy new.",
                                 "--brief", brief, "--json"])
    assert output.exit_code == 0, output.output
    assert json.loads(output.stdout)["requirements"] == ["no more than $500"]
    assert "Winner: Proposal A" in run_comparison(
        "Reuse existing equipment.", "Buy new.", json.dumps(RUBRIC), brief,
    )


def test_compare_api_and_rubric_formats(tmp_path):
    path = tmp_path / "rubric.json"
    path.write_text(json.dumps(RUBRIC))
    rubric = Rubric.load(path)
    assert rubric == Rubric.from_dict(RUBRIC)
    assert compare_items("Reuse existing equipment.", "Buy new equipment.", rubric).winner == "a"
    with pytest.raises(ValueError, match=r"rubric.criteria\[0\].description"):
        Rubric.from_dict({"name": "Delivery", "criteria": [{"name": "cost"}]})


def test_compare_input_errors(tmp_path):
    batch = tmp_path / "empty.jsonl"
    batch.write_text("\n")
    rubric = tmp_path / "invalid.json"
    rubric.write_text('{"name": "Delivery", "criteria": []}')
    for args, expected in [
        ([], "Supply two item arguments"),
        (["missing.md", "B"], "Use --text to pass literal text"),
        (["--batch", str(batch)], "add at least one JSON pair"),
        (["A", "B", "--rubric", str(rubric)], "rubric.criteria must be a non-empty list"),
    ]:
        output = runner.invoke(app, ["compare", *args])
        assert output.exit_code == 1
        assert expected in output.stderr


def test_a_weight_is_refused_with_what_to_do_instead():
    row = {"name": "cost", "description": "Check cost.", "weight": 2}
    with pytest.raises(ValueError, match="weight is not supported.*description what matters most"):
        Rubric.from_dict({"name": "Delivery", "criteria": [row]})


def test_compare_authentication_error(monkeypatch):
    class AuthenticationError(RuntimeError):
        pass

    def fail(**kwargs):
        raise AuthenticationError("Example private error details")

    monkeypatch.setattr(llm, "_completion", fail)
    for model, key in [("nvidia_nim/test", "NVIDIA_NIM_API_KEY"), ("openai/test", "OPENAI_API_KEY")]:
        output = runner.invoke(app, ["compare", "A", "B", "--model", model])
        assert output.exit_code == 1
        assert key in output.stderr
        assert "Example private error details" not in output.stderr


def test_compare_offline_miss(monkeypatch, tmp_path):
    monkeypatch.setenv("CONDORIUM_CACHE", str(tmp_path))
    monkeypatch.setenv("CONDORIUM_OFFLINE", "1")
    output = runner.invoke(app, ["compare", "A", "B"])
    assert output.exit_code == 1
    assert "CONDORIUM_OFFLINE" in output.stderr
    assert "NVIDIA_NIM_API_KEY" in output.stderr


def test_compare_ui_callback():
    rubric = json.dumps(RUBRIC)
    assert "Winner: Proposal A" in run_comparison("Reuse existing equipment.", "Buy new.", rubric)
    assert "Item B is empty" in run_comparison("Reuse existing equipment.", "", rubric)
    assert "Error: rubric.criteria is required" in run_comparison("A", "B", "name: Delivery")


@pytest.mark.parametrize("command", ["compare", "rank"])
@pytest.mark.parametrize("name", ["a.pdf", "b.docx", "notes.json", "plans/a", "..\\a"])
def test_an_absent_file_is_not_judged_as_a_proposal(tmp_path, monkeypatch, command, name):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, [command, name, "Buy new equipment."])
    assert result.exit_code == 1 and result.stdout == "", result.output
    assert f"no file named {name}" in result.stderr and "--text" in result.stderr
    assert len(result.stderr.splitlines()) == 1


@pytest.mark.parametrize("name", ["a.pdf", "a.docx", "a.md", "a"])
def test_a_binary_file_says_to_convert_it(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"%PDF-1.7\nplain ascii" if name.endswith("pdf") else b"PK\x03\x04\x00\x00")
    for args in (["compare", str(path), "B"], ["eval", "--file", str(path)]):
        result = runner.invoke(app, args)
        assert result.exit_code == 1 and "Convert it to plain text" in result.stderr, result.output
        assert len(result.stderr.splitlines()) == 1


def test_a_sentence_with_a_slash_or_a_number_stays_text():
    for value in ("Reuse existing equipment. Use and/or borrow", "3.5", "Reuse."):
        result = runner.invoke(app, ["compare", value, "Buy new equipment.", "--json"])
        assert "no file named" not in result.stderr, value


def test_criterion_scores_are_in_the_text_output(monkeypatch):
    def complete(*, model, messages, timeout, **kwargs):
        system, user = messages[0]["content"], messages[1]["content"]
        first = "a" if user.find("Reuse") < user.find("Buy") else "b"
        other = "b" if first == "a" else "a"
        scores = {first: {"cost": 5, "risk": 4}, other: {"cost": 2, "risk": 1}}
        if "the Skeptic" in system:
            scores = {first: {}, other: {}}
        return json.dumps({"preferred": first, "confidence": 4, "scores": scores,
                           "evidence": [{"proposal": first, "quote": "Reuse"}]})

    monkeypatch.setattr(llm, "_completion", complete)
    rubric = {"name": "R", "criteria": [{"name": n, "description": "D."} for n in ("cost", "risk")]}
    for first, second, cost, risk in (("Reuse.", "Buy.", "5/2", "4/1"),
                                      ("Buy.", "Reuse.", "2/5", "1/4")):
        output = run_comparison(first, second, json.dumps(rubric))
        assert ("Scores out of 5, Proposal A/Proposal B, by judge, skeptic, scientist\n"
                f"  cost: {cost}, -, {cost}\n  risk: {risk}, -, {risk}\n") in output


def test_the_scores_stay_short():
    output = run_comparison("Reuse existing equipment.", "Buy new.", json.dumps(RUBRIC))
    assert "Scores out of 5" in output and "  cost: 4/4, 4/4, 4/4" in output
