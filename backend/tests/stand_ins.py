from core import cli_manager
from services import accounts, adb_relay, claude_runtime, cli_info, cli_settings, plugin_secrets, settings_store

SCOPE = {
    "id": "test", "preset": True, "project_files": False, "cconnect": False,
    "guides": False, "tools": True, "search": False, "servers": False,
}


async def _none(*args, **kwargs):
    return None


async def _no_info(*args, **kwargs):
    return {}


def _unset(*args, **kwargs):
    return None


def quiet_cli(monkeypatch, tmp_path) -> None:
    """Leaves `run_prompt` with no CLI, account or setting of this machine to look at."""
    monkeypatch.setattr(cli_info, "server_info", _no_info)
    monkeypatch.setattr(cli_info, "effort_settings", lambda *args: ("high", False))
    monkeypatch.setattr(accounts, "context_scope", lambda account: SCOPE)
    monkeypatch.setattr(settings_store, "get", _unset)
    monkeypatch.setattr(cli_settings, "get", _unset)
    monkeypatch.setattr(cli_manager, "resolve_cli_path", lambda: "claude")
    monkeypatch.setattr(plugin_secrets, "reconcile", lambda: None)
    monkeypatch.setattr(adb_relay, "open_for", _none)
    monkeypatch.setattr(claude_runtime, "_model_to_run", lambda info, model, account: "model")
    monkeypatch.setattr(claude_runtime, "system_append", lambda *args: "")
    monkeypatch.setattr(claude_runtime, "_cli_env", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_cli_settings", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_window_env", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "compact_settings", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_shared_dir", lambda cwd: tmp_path)
