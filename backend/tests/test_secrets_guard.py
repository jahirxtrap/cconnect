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


async def test_key_gated_tools_need_the_key(tmp_path):
    result = await _check("mcp__cconnect__db_query", {"sql": "SELECT 1"}, tmp_path)
    assert _denied(result)
    assert "security key" in result["hookSpecificOutput"]["permissionDecisionReason"]
