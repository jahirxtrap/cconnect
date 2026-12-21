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


LINEUP = {"models": [
    {"value": "default", "resolvedModel": "claude-opus-5-6"},
    {"value": "opus", "resolvedModel": "claude-opus-5-6"},
    {"value": "sonnet[1m]", "resolvedModel": "claude-sonnet-5-6"},
    {"value": "fable[1m]", "resolvedModel": "claude-fable-5-2[1m]"},
    {"value": "haiku"},
]}


@pytest.mark.parametrize(("chosen", "told"), [
    ("default", "claude-opus-5-6"),
    ("", "claude-opus-5-6"),
    ("opus", "claude-opus-5-6"),
    ("sonnet[1m]", "claude-sonnet-5-6[1m]"),
    ("fable[1m]", "claude-fable-5-2[1m]"),
    ("haiku", "haiku"),
    ("claude-opus-4-8", "claude-opus-4-8"),
])
def test_a_claude_account_names_the_id_its_lineup_resolves(monkeypatch, chosen, told):
    monkeypatch.setattr(accounts, "provider_for", lambda account: {})
    assert cli_info.exact_model(LINEUP, chosen, "primary") == told


def test_a_provider_account_keeps_its_choice(provider):
    assert cli_info.exact_model(LINEUP, "opus", "nano") == "opus"


@pytest.mark.parametrize(("mode", "told"), [("plan", "opus"), ("default", "claude-opus-5-6"), ("yolo", "claude-opus-5-6")])
def test_plan_mode_leaves_the_alias_to_the_cli(monkeypatch, mode, told):
    monkeypatch.setattr(accounts, "provider_for", lambda account: {})
    assert claude_runtime._cli_model(LINEUP, "opus", "primary", mode) == told
