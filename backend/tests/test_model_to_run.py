import pytest

from services import accounts, claude_runtime, cli_info

INFO = {"models": [{"value": "default"}, {"value": "opus"}]}
PROVIDER_MODEL = "z-ai/glm-5.3-flash"


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(accounts, "provider_for", lambda account: {"base_url": "https://example.test", "model": PROVIDER_MODEL})
    monkeypatch.setattr(cli_info, "provider_model", lambda model, account=None: model in (PROVIDER_MODEL, "other/listed"))


@pytest.mark.parametrize("chosen", [None, "", "default", "missing/model"])
def test_a_provider_account_runs_its_own_model_by_name(provider, chosen):
    assert claude_runtime._model_to_run(INFO, chosen, "nano") == PROVIDER_MODEL


def test_a_listed_provider_model_runs_as_chosen(provider):
    assert claude_runtime._model_to_run(INFO, "other/listed", "nano") == "other/listed"


@pytest.mark.parametrize(("chosen", "run"), [(None, "default"), ("default", "default"), ("opus", "opus"), ("gone", "default")])
def test_a_claude_account_keeps_the_cli_default(monkeypatch, chosen, run):
    monkeypatch.setattr(accounts, "provider_for", lambda account: {})
    assert claude_runtime._model_to_run(INFO, chosen, "primary") == run
