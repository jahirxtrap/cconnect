import asyncio
import time

import pytest
from claude_agent_sdk import RateLimitEvent, RateLimitInfo, ResultMessage

from services import control_requests, persistent_sessions, usage

LATER = int(time.time()) + 3600
EARLIER = int(time.time()) - 60


def _limits(session: float, week: float | None = None, resets_at: int = LATER) -> RateLimitEvent:
    windows = {"five_hour": {"utilization": session, "resetsAt": resets_at}}
    if week is not None:
        windows["seven_day"] = {"utilization": week, "resetsAt": LATER}
    info = RateLimitInfo(status="allowed_warning", rate_limit_type="five_hour", raw={"unifiedWindows": windows})
    return RateLimitEvent(rate_limit_info=info, uuid="u", session_id="s")


def test_the_event_names_the_windows_the_cli_reports():
    event = usage.limits_event(_limits(0.25, 0.5).rate_limit_info)
    assert event == {
        "type": "rate_limit",
        "windows": [
            {"id": "session", "percent": 25, "resets_at": LATER, "severity": "warning"},
            {"id": "week", "percent": 50, "resets_at": LATER, "severity": "normal"},
        ],
    }
    assert usage.limits_event(RateLimitInfo(status="allowed")) is None


def test_a_window_past_its_reset_still_reaches_the_app():
    windows = usage.limits_event(_limits(0.9, 0.5, EARLIER).rate_limit_info)["windows"]
    usage.remember_windows("work", windows)
    assert usage.live_windows("work") == windows
    assert usage.live_windows("unknown") == []


@pytest.mark.parametrize("in_turn", [True, False])
async def test_the_limits_reach_the_chat_with_a_turn_open_or_not(monkeypatch, in_turn):
    async def messages(client):
        yield _limits(0.25)
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="s")

    async def listener(event):
        heard.append(event)

    heard: list[dict] = []
    monkeypatch.setattr(control_requests, "messages", messages)
    session = persistent_sessions.PersistentSession({"scope": "chat"})
    session.listener = listener
    if in_turn:
        session.bind(persistent_sessions.TurnBinding(None, None, None, None, None))
    inbox: asyncio.Queue = asyncio.Queue()
    await session._pump(None, inbox, asyncio.Event())
    assert [event["windows"][0]["percent"] for event in heard if event["type"] == "rate_limit"] == [25]
    assert not any(isinstance(inbox.get_nowait(), RateLimitEvent) for _ in range(inbox.qsize()))
