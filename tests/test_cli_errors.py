import pytest
from typer.testing import CliRunner

from condorium import cli, llm, ui
from condorium.config import SETTINGS, Settings


class AuthenticationError(Exception):
    status_code = 401


def test_eval_without_a_key_prints_one_line(sandbox, monkeypatch):
    def refuse(*args, **kwargs):
        raise AuthenticationError("missing api key")

    monkeypatch.setattr(llm, "_completion", refuse)
    result = CliRunner().invoke(cli.app, ["eval", "an idea", "--no-interview"])
    assert result.exit_code == 1
    assert "Authentication failed" in result.output and SETTINGS.model in result.output
    assert "Traceback" not in result.output and len(result.output.splitlines()) < 5


@pytest.mark.parametrize("args, env, expected", [
    ([], {}, "127.0.0.1"),
    (["--host", "0.0.0.0"], {}, "0.0.0.0"),
    ([], {"CONDORIUM_UI_HOST": "0.0.0.0"}, "0.0.0.0"),
])
def test_ui_listens_locally_unless_asked(monkeypatch, args, env, expected):
    launched = {}

    class App:
        def queue(self):
            return self

        def launch(self, **kwargs):
            launched.update(kwargs)

    monkeypatch.delenv("CONDORIUM_UI_HOST", raising=False)
    monkeypatch.setattr("condorium.ui.build_app", App)
    result = CliRunner().invoke(cli.app, ["ui", *args], env=env)
    assert result.exit_code == 0, result.output
    assert launched["server_name"] == expected


@pytest.mark.parametrize("args", [["show", "nope"], ["report", "nope"], ["pitch", "nope"],
                                  ["record", "nope", "--result", "2nd place"]])
def test_unknown_evaluation_is_one_line_and_writes_nothing(sandbox, args):
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code == 1
    assert "No evaluation named 'nope'" in result.output and "panel history" in result.output
    assert "Traceback" not in result.output
    assert not (SETTINGS.evaluations_dir / "nope").exists()


@pytest.mark.parametrize("content", ["", "[1]", "{}", '{"x": 1}', "\xff"])
def test_demo_refuses_a_file_that_is_not_a_trace(tmp_path, content):
    path = tmp_path / "x.json"
    path.write_text(content)
    result = CliRunner().invoke(cli.app, ["demo", str(path)])
    assert result.exit_code == 1 and result.output.startswith("Error:")


def test_maintenance_commands_explain_what_is_missing(sandbox):
    result = CliRunner().invoke(cli.app, ["ingest", "https://example.org"])
    assert result.exit_code == 1 and "needs a clone of the repository" in result.output
    (sandbox / "scripts").mkdir()
    (sandbox / "scripts/ingest_winners.py").touch()
    result = CliRunner().invoke(cli.app, ["ingest", "missing.txt"])
    assert result.exit_code == 1 and "no file named missing.txt" in result.output


def test_a_setting_that_is_not_a_number_is_named(monkeypatch):
    monkeypatch.setenv("CONDORIUM_LLM_TIMEOUT", "soon")
    with pytest.raises(SystemExit, match="CONDORIUM_LLM_TIMEOUT must be a whole number"):
        Settings()
    monkeypatch.setenv("CONDORIUM_LLM_TIMEOUT", "600")
    monkeypatch.setenv("CONDORIUM_LLM_RETRIES", "0")
    assert (Settings().llm_timeout, Settings().llm_retries) == (600, 0)


@pytest.mark.parametrize("name", ["CONDORIUM_RPM", "CONDORIUM_MAX_CALLS"])
def test_a_pace_that_is_not_a_number_is_named(sandbox, monkeypatch, name):
    monkeypatch.setenv(name, "abc")
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "not-a-key")
    result = CliRunner().invoke(cli.app, ["compare", "one plan", "another plan"])
    assert f"{name} must be a number, not 'abc'" in _one_line(result)


@pytest.mark.parametrize("args, expected", [
    (["generate", "--source", "absent"], "absent"),
    (["tournament", "--sources", "hackathon,absent"], "absent"),
    (["tournament", "--sources", ","], "hackathon, scientist, historian"),
    (["eval", "an idea", "--lang", "de"], "'de'"),
])
def test_an_unknown_source_or_language_is_refused_before_any_call(sandbox, monkeypatch, args, expected):
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: pytest.fail("a call was sent"))
    assert expected in _one_line(CliRunner().invoke(cli.app, args))


def test_two_identical_texts_are_refused_before_any_call(sandbox, monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: pytest.fail("a call was sent"))
    batch = tmp_path / "pairs.jsonl"
    batch.write_text('{"a": "one plan", "b": "another plan"}\n{"a": "one plan", "b": "one  plan"}\n')
    for args in (["compare", "one plan", "one  plan"], ["compare", "--batch", str(batch)]):
        assert "have the same text" in _one_line(CliRunner().invoke(cli.app, args))


def test_history_prints_whole_identifiers(sandbox):
    name = "2026-12-22-a-rather-long-identifier-1a2b3c"
    (SETTINGS.evaluations_dir / name).mkdir(parents=True)
    (SETTINGS.evaluations_dir / name / "trace.json").write_text(
        '{"eval_id": "%s", "idea": {"title": "%s"}}' % (name, "a long title " * 9))
    assert name in CliRunner().invoke(cli.app, ["history"]).output


def _failing(name, message, status):
    """An exception shaped like the LiteLLM one: same class name, message and status."""
    kind = type(name, (Exception,), {"__module__": "litellm.exceptions", "status_code": status})

    def fail(*args, **kwargs):
        raise kind(message)

    return fail


def _one_line(result):
    assert result.exit_code == 1, result.output
    assert result.stderr.startswith("Error: ") and len(result.stderr.splitlines()) == 1, result.output
    return result.stderr


@pytest.mark.parametrize("name, message, status, expected", [
    ("ContextWindowExceededError", "This model's maximum context length is 8192 tokens.", 400,
     "too long for"),
    ("BadRequestError", "the request exceeds the available context size", 400, "too long for"),
    ("Timeout", "Read timed out.", 408, "CONDORIUM_LLM_TIMEOUT"),
    ("InternalServerError", "Hosted_vllmException - [Errno 111] Connection refused", 500,
     "no server answered"),
    ("APIConnectionError", "OllamaException - [Errno 111] Connection refused", 500,
     "no server answered"),
    ("InternalServerError", "OpenAIException - Connection error.", 500, "no server answered"),
    ("InternalServerError", "internal error", 500, "HTTP 500"),
])
def test_each_model_failure_has_its_own_line(sandbox, monkeypatch, name, message, status, expected):
    monkeypatch.setattr(llm, "_completion", _failing(name, message, status))
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    for args in (["compare", "A", "B"], ["eval", "an idea", "--no-interview"]):
        assert expected in _one_line(CliRunner().invoke(cli.app, args))


@pytest.mark.parametrize("reply", ["", "I like it.", "[1, 2]"])
def test_eval_with_an_unreadable_reply_prints_one_line(sandbox, monkeypatch, reply):
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: reply)
    result = CliRunner().invoke(cli.app, ["eval", "an idea", "--no-interview"])
    assert "not the JSON asked for" in _one_line(result)


@pytest.mark.parametrize("args", [["eval", "--file", "absent.md"],
                                  ["tournament", "--context", "absent.txt"],
                                  ["bench", "--dataset", "absent.csv"],
                                  ["bench", "--sycophancy", "--dataset", "absent.csv"],
                                  ["bench", "--versus", "--dataset", "absent.csv"]])
def test_an_absent_input_file_is_one_line(sandbox, args):
    assert args[-1] in _one_line(CliRunner().invoke(cli.app, args))


def test_the_provider_library_keeps_quiet(monkeypatch):
    import litellm

    monkeypatch.setattr(litellm, "suppress_debug_info", False)
    monkeypatch.setattr(litellm, "completion", _failing("APIError", "boom", 500))
    with pytest.raises(Exception, match="boom"):
        llm._completion(model="openai/x", messages=[], timeout=1)
    assert litellm.suppress_debug_info is True


def test_a_huge_text_is_announced_before_it_is_sent(sandbox, monkeypatch, tmp_path):
    order = []
    monkeypatch.setattr(llm, "_completion", lambda **kwargs: order.append("sent") or "{}")
    huge = tmp_path / "huge.md"
    huge.write_text("word " * 20_001)
    for args in (["compare", str(huge), "B"], ["rank", str(huge), "B", "C"],
                 ["eval", "--file", str(huge), "--no-interview"]):
        result = CliRunner().invoke(cli.app, args)
        assert "words" in result.stderr and "20,00" in result.stderr, args
        assert result.stderr.startswith("Warning:"), args
    result = CliRunner().invoke(cli.app, ["compare", "A", "B"])
    assert "Warning" not in result.output
    assert "Warning: 20,002 words" in ui.run_comparison(
        huge.read_text(), "B", "name: R\ncriteria:\n  - name: c\n    description: C.\n")


def test_every_command_starts_from_the_same_default_model(monkeypatch):
    from condorium import comparison
    from condorium.compare import MODEL

    monkeypatch.delenv("CONDORIUM_MODEL", raising=False)
    assert Settings().model == comparison.comparison_model() == MODEL
