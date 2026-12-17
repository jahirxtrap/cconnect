"""Live updates for the shared folder over WebSocket."""

from core import paths
from services import shared as shared_service
from services.directory_watch import DirectoryWatchHub


def _snapshot(path: str) -> dict:
    try:
        entries, role = shared_service.list_entries(path), shared_service.role_at(path)
    except Exception:
        entries, role = [], None
    return {"type": "snapshot", "path": path, "role": role, "entries": entries}


hub = DirectoryWatchHub(paths.SHARED_DIR, _snapshot)
