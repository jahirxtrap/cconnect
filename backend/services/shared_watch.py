"""Live updates for the shared folder over WebSocket."""

from core import paths
from services import shared as shared_service
from services import temp
from services.directory_watch import DirectoryWatchHub


def _snapshot(path: str) -> dict:
    try:
        entries, role = shared_service.list_entries(path), shared_service.role_at(path)
        temp_item = temp.holder_of(shared_service.located(path))
    except Exception:
        entries, role, temp_item = [], None, None
    return {"type": "snapshot", "path": path, "role": role, "temp_item": temp_item, "entries": entries}


hub = DirectoryWatchHub(paths.SHARED_DIR, _snapshot)
temp.follow(hub.refresh)
