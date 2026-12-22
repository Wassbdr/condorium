"""Web UI logic, keyless: example traces and a live run on the mock LLM."""

import pytest

from condorium import ui


def test_bundled_traces_carry_the_label_of_their_kind(sandbox):
    traces = ui.demo_traces()
    assert len(traces) == 4 and "recorded" not in next(iter(traces))
    for name, path in traces.items():
        frames = list(ui.replay(path, pause=0))
        assert len(frames) > 10
        if name.endswith("(illustrative)"):
            assert all("Illustrative example" in f and "recorded" not in f.lower()
                       for f in frames)
        else:
            assert all("Replay of a recorded run" in f for f in frames)
        assert "Verdict:" in frames[-1] and "No average" in frames[-1]
        assert "median(others' blind scores) + 3" in frames[-1]


def test_live_streams_every_round(mock_llm, sandbox):
    frames = list(ui.live("Compost Courier", "Food scraps to gardens.", "general"))
    assert "Live run" in frames[-1]
    assert "Verdict:" in frames[-1]
    assert frames[-1].count("| ") > 10  # one row per agent
    assert any("round 1" in f.lower() for f in frames)


def test_capped_believer_is_rendered():
    rec = {"idea": {"title": "x"},
           "round1": {"believer": {"score": 10}, "judge": {"score": 4}, "skeptic": {"score": 4}},
           "round2": {"believer": {"score": 7, "uncapped_score": 10, "capped": True}}}
    md = ui.render(rec, ui.trace_note(rec))
    assert "capped to 7" in md and "= **7**" in md


def test_only_a_trace_with_a_recorded_block_is_called_recorded():
    rec = {"recorded": {"model": "some/model", "date_utc": "2026-01-02"}}
    note = ui.trace_note(rec)
    assert "Replay of a recorded run" in note and "some/model" in note
    assert "recorded" not in ui.trace_note({"idea": {"provenance": "user"}}).lower()


def test_app_builds(sandbox):
    pytest.importorskip("gradio")
    assert ui.build_app() is not None
