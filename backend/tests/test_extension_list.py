import pytest

from mcps import extensions
from services import mcp_remote


@pytest.mark.parametrize("kind", extensions.KINDS)
async def test_every_kind_is_listed(kind, monkeypatch):
    monkeypatch.setattr(mcp_remote, "held_urls", set)
    assert isinstance(await extensions._listed(kind, None), list)
