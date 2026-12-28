import logging

import pytest

from middleware.public_auth import MCP_PATHS, TOKEN_PATHS
from services import system_monitor


@pytest.fixture(autouse=True)
def token_paths(monkeypatch):
    monkeypatch.setattr(system_monitor, "_token_paths", system_monitor._token_pattern(TOKEN_PATHS))
    monkeypatch.setattr(system_monitor, "_mcp_paths", MCP_PATHS)


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        (
            '127.0.0.1:40536 - "POST /api/mcp/lazy/FJ-UJPxAlGNcjoUI9yNz5L84WcW-E HTTP/1.1" 202',
            '127.0.0.1:40536 - "POST /api/mcp/lazy/*** HTTP/1.1" 202',
        ),
        ('"GET /api/mcp/agent/zMezjrgMgcsc1b6oNiaig4g_PWEuKP HTTP/1.1" 200', '"GET /api/mcp/agent/*** HTTP/1.1" 200'),
        ('"POST /api/terminal/hook/abc123-XYZ/stop HTTP/1.1" 200', '"POST /api/terminal/hook/***/stop HTTP/1.1" 200'),
        ('"GET /api/pages/p_9Fk2/index.html?v=3 HTTP/1.1" 200', '"GET /api/pages/***/index.html?v=3 HTTP/1.1" 200'),
        ('"POST /api/provider/tok_77/v1/messages HTTP/1.1" 200', '"POST /api/provider/***/v1/messages HTTP/1.1" 200'),
    ],
)
def test_token_segments_are_hidden(line, shown):
    assert system_monitor._redacted(line) == shown


@pytest.mark.parametrize(
    ("method", "path", "status", "kept"),
    [
        ("POST", "/api/mcp/lazy/FJ-UJPxAlGNcjoUI9yNz5L84WcW-E", 202, False),
        ("POST", "/api/mcp/lazy/FJ-UJPxAlGNcjoUI9yNz5L84WcW-E", 400, False),
        ("POST", "/api/mcp/lazy/FJ-UJPxAlGNcjoUI9yNz5L84WcW-E", 404, True),
        ("POST", "/api/mcp/agent/zMezjrgMgcsc1b6oNiaig4g", 200, False),
        ("POST", "/api/provider/tok_77/v1/messages", 200, True),
        ("POST", "/api/provider/tok_77/v1/messages", 400, True),
        ("GET", "/api/health", 200, False),
        ("GET", "/api/system/logs?after=3", 200, False),
        ("GET", "/api/system/logs?after=3", 500, True),
        ("OPTIONS", "/api/settings", 200, False),
        ("OPTIONS", "/api/settings", 400, True),
        ("GET", "/api/settings", 200, True),
        ("GET", "/api/mcp/sign-in/callback", 200, True),
        ("GET", "/api/shared/api/health/notes.md", 200, True),
    ],
)
def test_the_log_leaves_routine_requests_out_and_keeps_their_failures(method, path, status, kept):
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", method, path, "1.1", status), None)
    assert system_monitor._routine(record) is not kept


@pytest.mark.parametrize(("line", "args", "kept"), [("connection open", (), False), ('%s - "WebSocket %s" [accepted]', ("127.0.0.1:1", "/api/chat/ws"), True), ("Application startup complete.", (), True)])
def test_a_socket_is_told_once(line, args, kept):
    assert system_monitor._routine(logging.LogRecord("uvicorn.error", logging.INFO, "", 0, line, args, None)) is not kept


def test_other_paths_are_untouched():
    line = '"GET /api/sessions/2f1c9a7e-4b1d-4c55-9a33-0d6f7e2b8c11/messages?limit=2 HTTP/1.1" 200'
    assert system_monitor._redacted(line) == line
