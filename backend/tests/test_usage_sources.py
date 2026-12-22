import asyncio

import pytest

from services import accounts, claude_assets, control_requests, usage_sources

PLAN = {"id": "plan", "logged_in": True, "provider": None}
SIGNED_OUT = {"id": "out", "logged_in": False, "provider": None}
PROVIDER = {"id": "provider", "logged_in": True, "provider": {"base_url": "http://localhost"}}


@pytest.fixture
def cli(monkeypatch):
    asked: list[tuple[dict, dict]] = []
    answer = {"behaviors": {"day": {"models": [{"name": "opus", "pct": 70}], "mcp_servers": [{"name": "plugin:a:a", "pct": 3}, {"name": "b"}]}}}

    async def ask_once(cwd, request, timeout, env):
        await asyncio.sleep(0)
        asked.append((request, env))
        return answer

    monkeypatch.setattr(usage_sources, "_reading", None)
    monkeypatch.setattr(control_requests, "ask_once", ask_once)
    monkeypatch.setattr(claude_assets, "mcp_label", lambda name: name.rsplit(":", 1)[-1])
    monkeypatch.setattr(accounts, "list_accounts", lambda: [SIGNED_OUT, PROVIDER, PLAN])
    monkeypatch.setattr(accounts, "default_account", lambda: "provider")
    monkeypatch.setattr(accounts, "env_for", lambda account: {"account": account})
    return asked, answer


async def test_one_cli_on_a_planned_account_answers_everyone_who_asks_at_once(cli):
    asked, _ = cli
    first, second = await asyncio.gather(usage_sources.read(), usage_sources.read())
    assert first is second
    assert asked == [({"subtype": "get_usage"}, {"account": "plan"})]
    assert first["day"]["models"] == [{"key": "opus", "label": "opus", "percent": 70.0}]
    assert first["day"]["mcp_servers"] == [{"key": "plugin:a:a", "label": "a", "percent": 3.0}]
    assert first["day"]["skills"] == first["week"]["models"] == []


async def test_nothing_is_told_without_a_planned_account_or_an_answer(cli, monkeypatch):
    asked, answer = cli
    answer["behaviors"] = None
    assert await usage_sources.read() is None
    monkeypatch.setattr(accounts, "list_accounts", lambda: [SIGNED_OUT, PROVIDER])
    assert await usage_sources.read() is None
    assert len(asked) == 1
