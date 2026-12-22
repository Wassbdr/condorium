import pytest
from typer.testing import CliRunner

from condorium import cli, llm
from condorium.config import SETTINGS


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
