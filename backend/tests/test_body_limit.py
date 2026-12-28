import pytest
from fastapi import FastAPI, Request
from httpx2 import ASGITransport, AsyncClient

from middleware import security
from middleware.error_handler import register_error_handlers


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setattr(security, "MAX_BODY_SIZE", 10)
    app = FastAPI()
    security.register_security_middleware(app)
    register_error_handlers(app)

    @app.put("/api/{path:path}")
    async def read(request: Request, path: str):
        return {"read": len(await request.body())}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://server") as found:
        yield found


async def _parts():
    for _ in range(4):
        yield b"12345678"


@pytest.mark.parametrize("path", ["shared/notes.txt", "devices/serial/storage/sdcard/a.bin", "connections/hosts/home/files/tmp/a.bin"])
async def test_a_streamed_upload_has_no_size_cap(client, path):
    assert (await client.put(f"/api/{path}", content=_parts())).json() == {"read": 32}


@pytest.mark.parametrize("path", ["claude/prompt", "devices/signing", "connections/hosts"])
@pytest.mark.parametrize("sized", [True, False])
async def test_any_other_body_stops_at_the_cap(client, path, sized):
    answer = await client.put(f"/api/{path}", content=b"1" * 32 if sized else _parts())
    assert (answer.status_code, answer.json()["success"]) == (413, False)
