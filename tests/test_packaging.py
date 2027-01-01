import sys
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from condorium import __version__
from condorium.cli import app

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_dockerfile_copies_every_path_the_wheel_force_includes():
    copied = [line.split()[1] for line in
              (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
              if line.startswith("COPY ")]
    wheel = PYPROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]
    for path in wheel["force-include"]:
        assert any(path == c or path.startswith(c + "/") for c in copied), path


def test_version_is_the_same_everywhere():
    assert __version__ == PYPROJECT["project"]["version"]
    assert f"{__version__}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0 and result.output == f"condorium {__version__}\n"


def test_docker_web_ui_stays_reachable():
    assert "ENV CONDORIUM_UI_HOST=0.0.0.0" in (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_the_web_app_without_gradio_names_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "condorium.ui", None)
    result = CliRunner().invoke(app, ["ui"])
    assert result.exit_code == 1 and "condorium[ui] @ git+" in result.output, result.output


@pytest.mark.parametrize("args", [["report", "some-id"], ["dashboard"]])
def test_charts_without_plotly_name_the_extra(monkeypatch, args):
    monkeypatch.setattr("condorium.cli._saved", lambda eval_id: {})
    monkeypatch.setitem(sys.modules, "plotly", None)
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", None)
    monkeypatch.delitem(sys.modules, "condorium.analytics.viz", raising=False)
    monkeypatch.delattr("condorium.analytics.viz", raising=False)
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 1 and "condorium[report]" in result.output, result.output
    assert len(result.output.splitlines()) == 1
