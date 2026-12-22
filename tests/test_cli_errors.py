import pytest
from typer.testing import CliRunner

from condorium import cli, llm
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


@pytest.mark.parametrize("content", ["", "[1]", "{}", "\xff"])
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
