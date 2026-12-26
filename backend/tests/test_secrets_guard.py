import ctypes
import os

import pytest

from core import paths
from services import claude_runtime

SERVER_ENV = paths.SECRET_ENV_FILES[0]


def _denied(result: dict) -> bool:
    return result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


async def _check(tool: str, tool_input: dict, cwd, unlocked: bool = False) -> dict:
    guard = claude_runtime._secrets_guard(lambda: unlocked)
    return await guard({"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd)}, None, None)


async def test_reading_the_server_env_is_refused():
    assert _denied(await _check("Read", {"file_path": str(SERVER_ENV)}, SERVER_ENV.parent))


@pytest.mark.parametrize("command", ["cat .env", "cat ./.env", "grep KEY .env | head", "cp .env /tmp/copied", f"less {SERVER_ENV}"])
async def test_shell_commands_that_reach_it_are_refused(command):
    assert _denied(await _check("Bash", {"command": command}, SERVER_ENV.parent))


async def test_a_path_through_its_folder_is_refused():
    command = f"cat {SERVER_ENV.parent.name}/.env"
    assert _denied(await _check("Bash", {"command": command}, SERVER_ENV.parent.parent))


async def test_writing_over_it_is_refused():
    assert _denied(await _check("Write", {"file_path": str(SERVER_ENV), "content": "KEY=1"}, SERVER_ENV.parent))


@pytest.mark.parametrize("command", ["cat .env.example", "cat .envrc", "echo env"])
async def test_lookalike_names_pass(command):
    assert not _denied(await _check("Bash", {"command": command}, SERVER_ENV.parent))


async def test_another_projects_env_passes(tmp_path):
    assert not _denied(await _check("Bash", {"command": "cat .env"}, tmp_path))


async def test_text_being_written_may_name_it(tmp_path):
    tool_input = {"file_path": str(tmp_path / "notes.md"), "content": f"The keys live in {SERVER_ENV}"}
    assert not _denied(await _check("Write", tool_input, SERVER_ENV.parent))


async def test_a_turn_with_the_key_reaches_it():
    assert await _check("Read", {"file_path": str(SERVER_ENV)}, SERVER_ENV.parent, unlocked=True) == {}


@pytest.mark.parametrize(("tool", "field"), [("mcp__cconnect__chat_send", "files"), ("mcp__cconnect__share_files", "paths")])
async def test_a_file_handed_over_is_looked_for_where_the_tool_does(tool, field, tmp_path):
    guard = claude_runtime._secrets_guard(lambda: False, str(SERVER_ENV.parent))
    for name, refused in ((".env", True), (str(SERVER_ENV), True), ("notes.md", False)):
        asked = {"tool_name": tool, "tool_input": {field: [name]}, "cwd": str(tmp_path)}
        assert _denied(await guard(asked, None, None)) is refused


@pytest.mark.parametrize("written", ["~/home of keys/.env", "@~/home of keys/.env", '@"~/home of keys/.env"', "see '~/home of keys/.env' now"])
async def test_it_is_known_however_its_path_is_written(written, tmp_path, monkeypatch):
    secret = tmp_path / "home of keys" / ".env"
    monkeypatch.setattr(claude_runtime, "_ENV_KEYS", {os.path.normcase(str(secret.resolve()))})
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    assert _denied(await _check("mcp__cconnect__chat_send", {"files": [written]}, tmp_path))


async def test_another_name_of_the_same_file_is_the_same_secret(tmp_path, monkeypatch):
    secret, other = tmp_path / ".env", tmp_path / "copy.env"
    secret.write_text("KEY=1", encoding="utf-8")
    os.link(secret, other)
    monkeypatch.setattr(claude_runtime.paths, "SECRET_ENV_FILES", (tmp_path / "gone.env", secret))
    assert _denied(await _check("Read", {"file_path": str(other)}, tmp_path))
    assert claude_runtime.needs_key_to_send("read @copy.env", str(tmp_path))
    upper = tmp_path / ".ENV"
    assert upper.exists() is bool(claude_runtime.needs_key_to_send("read @.ENV", str(tmp_path)))


@pytest.fixture
def secret(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("KEY=1", encoding="utf-8")
    monkeypatch.setattr(claude_runtime.paths, "SECRET_ENV_FILES", (path,))
    return path


async def test_a_name_that_does_not_look_like_it_is_known_too(secret):
    os.link(secret, secret.parent / "notes.md")
    (secret.parent / "other.md").write_text("x", encoding="utf-8")
    assert _denied(await _check("Read", {"file_path": str(secret.parent / "notes.md")}, secret.parent))
    assert not _denied(await _check("Read", {"file_path": "other.md"}, secret.parent))
    barred = ["@notes.md", "@notes.md.", "@notes.md)", "@notes.md?!", "@notes.md#L1", '@"notes.md"', '@"a b/../notes.md#L1']
    assert [text for text in barred if not claude_runtime.needs_key_to_send(f"see {text}", str(secret.parent))] == []
    assert not claude_runtime.needs_key_to_send("see @other.md, not notes.md", str(secret.parent))


@pytest.mark.skipif(os.name != "nt", reason="short names are Windows' own")
async def test_the_short_name_windows_gives_it_is_known(secret):
    short =ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetShortPathNameW(str(secret), short, len(short))
    name = os.path.basename(short.value)
    if name == secret.name:
        pytest.skip("this volume gives no short names")
    assert claude_runtime.needs_key_to_send(f"see @{name}, now", str(secret.parent))
    assert _denied(await _check("Bash", {"command": f"echo $(cat {name})"}, secret.parent))


def test_a_prompt_without_the_key_neither_runs_a_command_nor_attaches_it():
    folder = str(SERVER_ENV.parent)
    barred = [
        'read @"a b/../.env#L1', f'read @"a b/../.env#L1\n@"{SERVER_ENV.parent}/my file.txt"',
        "<bash-input>ls</bash-input>", "read @.env", f'read @"{SERVER_ENV}"', "read @.env#L1-9", "read @.env#.env", 'read @".env#x/.env"',
        'read @"a\n/../.env"', 'read @"a\n@.env b"', 'read @"a @.env b"', f'read @"a\n@"../{SERVER_ENV.parent.name}/.env"',
        "read @a\x1f/../.env", "read @a\x85/../.env", "read @a\ufeff@.env", "read @.env.",
    ]
    assert [text for text in barred if not claude_runtime.needs_key_to_send(text, folder)] == []
    assert not any(claude_runtime.needs_key_to_send(text, folder) for text in ("what is .env for?", "mail me@example.com", "see @notes.md"))


async def test_key_gated_tools_need_the_key(tmp_path):
    result = await _check("mcp__cconnect__db_query", {"sql": "SELECT 1"}, tmp_path)
    assert _denied(result)
    assert "security key" in result["hookSpecificOutput"]["permissionDecisionReason"]
