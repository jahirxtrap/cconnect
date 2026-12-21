import pytest

from middleware.public_auth import TOKEN_PATHS
from services import system_monitor


@pytest.fixture(autouse=True)
def token_paths(monkeypatch):
    monkeypatch.setattr(system_monitor, "_token_paths", system_monitor._token_pattern(TOKEN_PATHS))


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


def test_other_paths_are_untouched():
    line = '"GET /api/sessions/2f1c9a7e-4b1d-4c55-9a33-0d6f7e2b8c11/messages?limit=2 HTTP/1.1" 200'
    assert system_monitor._redacted(line) == line
