"""Without a key, a known hosted provider is refused before anything is imported or sent."""

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from condorium import llm

CHILD = """
import socket, sys
def refuse(*args, **kwargs):
    raise AssertionError("network access")
socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = refuse
from typer.testing import CliRunner
from condorium.cli import app
result = CliRunner().invoke(app, sys.argv[1:])
print(result.output)
assert result.exit_code == 1, result.exception
assert "litellm" not in sys.modules, "litellm was imported"
"""


@pytest.mark.parametrize("args, variable", [
    (["compare", "A", "B"], "NVIDIA_NIM_API_KEY"),
    (["eval", "an idea", "--no-interview"], "NVIDIA_NIM_API_KEY"),
])
def test_no_key_means_no_import_and_no_connection(sandbox, args, variable):
    env = {"PATH": os.environ["PATH"], "HOME": str(sandbox), "CONDORIUM_HOME": str(sandbox),
           "LITELLM_MODE": "PRODUCTION", "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", CHILD, *args], env=env, cwd=sandbox,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"Set {variable}" in done.stdout and "panel demo" in done.stdout


@pytest.fixture
def keyless(monkeypatch):
    for keys, bases in llm.PROVIDER_KEYS.values():
        for name in (*keys, *bases):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LITELLM_MODE", "PRODUCTION")
    monkeypatch.delitem(sys.modules, "litellm", raising=False)


@pytest.mark.parametrize("model", [
    "ollama/llama3", "hosted_vllm/m", "lm_studio/m", "someone_new/m", "local-model",
])
def test_local_and_unknown_providers_pass(keyless, model):
    llm.check_api_key(model, {})


@pytest.mark.parametrize("model, request_, env", [
    ("openai/m", {"api_base": "http://127.0.0.1:1/v1"}, {}),
    ("openai/m", {}, {"OPENAI_API_BASE": "http://127.0.0.1:1/v1"}),
    ("nvidia_nim/m", {}, {"NIM_API_KEY": "placeholder"}),
    ("gemini/m", {}, {"GOOGLE_API_KEY": "placeholder"}),
])
def test_a_key_or_a_custom_server_passes(keyless, monkeypatch, model, request_, env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    llm.check_api_key(model, request_)


def test_a_missing_key_is_not_retried(keyless, monkeypatch):
    slept = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    with llm.usage_meter() as meter, llm.call_budget(None) as budget:
        with pytest.raises(llm.MissingAPIKey, match="OPENAI_API_KEY"):
            llm.complete_text("s", "u", model="openai/m")
    assert not slept and budget.attempts == 0 and meter.calls == 0


def test_a_spent_call_budget_is_reported_before_the_key(keyless):
    with llm.call_budget(0), pytest.raises(llm.CallBudgetExceeded):
        llm.complete_text("s", "u", model="openai/m")


def test_a_cache_replay_needs_no_key(keyless, monkeypatch, tmp_path):
    monkeypatch.setenv("CONDORIUM_CACHE", str(tmp_path))
    with monkeypatch.context() as recording:
        recording.setattr(llm, "_completion", lambda **kwargs: "recorded")
        assert llm.complete_text("s", "u", model="openai/m") == "recorded"
    monkeypatch.setenv("CONDORIUM_OFFLINE", "1")
    assert llm.complete_text("s", "u", model="openai/m") == "recorded"


@pytest.mark.parametrize("user_value, expected", [(None, "True"), ("False", "False")])
def test_price_list_is_local_unless_the_user_chose(monkeypatch, user_value, expected):
    name = "LITELLM_LOCAL_MODEL_COST_MAP"
    monkeypatch.setenv(name, user_value or "")
    if user_value is None:
        monkeypatch.delenv(name)
    reply = SimpleNamespace(usage=None, choices=[SimpleNamespace(
        message=SimpleNamespace(content="ok"))])
    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=lambda **kw: reply))
    assert llm._completion(model="ollama/m", messages=[], timeout=1) == "ok"
    assert os.environ[name] == expected
