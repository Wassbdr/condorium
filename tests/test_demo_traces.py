"""The bundled traces: two real runs, two hand-written examples, never confused."""

import json
from pathlib import Path

from typer.testing import CliRunner

from condorium import cli, display
from condorium.analytics.viz import synthesis_html

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _load(folder):
    paths = sorted((FIXTURES / folder).glob("*.json"))
    assert len(paths) == 2
    return [json.loads(p.read_text(encoding="utf-8")) for p in paths]


def test_recorded_traces_say_how_they_were_recorded():
    for trace in _load("demo"):
        recorded = trace["recorded"]
        assert recorded["model"] and recorded["date_utc"] and recorded["calls"] > 0
        assert display.trace_label(trace)[0] == "REPLAY OF A RECORDED RUN"


def test_hand_written_traces_have_no_recorded_block():
    for trace in _load("illustrative"):
        assert "recorded" not in trace
        assert display.trace_label(trace)[0] == "ILLUSTRATIVE EXAMPLE"


def test_demo_command_labels_each_kind(sandbox, monkeypatch):
    monkeypatch.setattr(display.console, "_width", 200)
    for args, shown, hidden in [
        ([], "REPLAY OF A RECORDED RUN", "ILLUSTRATIVE EXAMPLE"),
        (["--illustrative"], "ILLUSTRATIVE EXAMPLE", "REPLAY OF A RECORDED RUN"),
    ]:
        result = CliRunner().invoke(cli.app, ["demo", *args])
        assert result.exit_code == 0, result.output
        assert shown in result.output and hidden not in result.output


def test_demo_shows_the_debate_result(sandbox, monkeypatch):
    monkeypatch.setattr(display.console, "_width", 200)
    output = CliRunner().invoke(cli.app, ["demo"]).output
    assert "Targeted debate: resolved" in output
    assert "believer narrowed, strategist narrowed" in output


def _record(*scores):
    return {"round2": {name: {"score": score}
                       for name, score in zip(("judge", "skeptic"), scores)}}


def test_disagreement_note_is_recomputed_from_the_scores():
    def note(record, gap):
        return display.disagreement_note(record, {"agents": ["judge", "skeptic"], "gap": gap})

    assert note(_record(5, 5), 0) == "same score, different reasons"
    assert note(_record(7, 5), 2) == "scores 2 points apart"
    assert note(_record(5, 4), 0) == "scores 1 point apart; the model declared a gap of 0"
    assert note(_record(5, None), 0) == "same score, different reasons, as declared by the model"
    assert note(_record(5, None), None) == "gap not given"


def test_html_report_keeps_every_disagreement_and_escapes_model_text():
    record = _load("demo")[1]
    record["synthesis"]["disagreements"][0]["positions"] = "<script>x</script>"
    page = synthesis_html(record)
    assert page.count("<li>") == len(record["synthesis"]["disagreements"])
    assert "<script>" not in page and "(critical)" in page and "declared a gap of 0" in page


def test_revision_mark_follows_the_scores_not_the_declared_word(monkeypatch):
    monkeypatch.setattr(display.console, "_width", 160)
    trace = {
        "round1": {"judge": {"score": 6}, "skeptic": {"score": 5}, "investor": {"score": 5}},
        "round2": {"judge": {"score": 5, "revision": "maintained"},
                   "skeptic": {"score": 5, "revision": "maintained: nothing new"},
                   "investor": {"score": 5, "revision": "new reason, same score"}},
    }
    with display.console.capture() as capture:
        display.show_evaluation(trace)
    rows = {name: line for line in capture.get().splitlines()
            for name in trace["round1"] if name in line}
    assert "↺" in rows["judge"]
    assert "↺" not in rows["skeptic"]
    assert "↺" in rows["investor"]
