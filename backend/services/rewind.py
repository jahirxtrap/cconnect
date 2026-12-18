"""File/conversation rewind on the CLI's native checkpointing.

Files restore via the ``rewind_files`` control request (dry_run = +/- preview). The
conversation restores via ``--resume-session-at`` on the NEXT turn (it branches the
same transcript), so the chosen anchor stays pending here until that turn runs.
"""

from typing import Any, Optional

from loguru import logger

from core.db import Session
from core.models import PendingRewind
from services import control_requests


def get_pending(session_id: Optional[str]) -> Optional[str]:
    if not session_id:
        return None
    with Session() as session:
        row = session.get(PendingRewind, session_id)
    return row.anchor_uuid if row is not None else None


def set_pending(session_id: str, anchor_uuid: str) -> None:
    with Session() as session:
        session.merge(PendingRewind(session_id=session_id, anchor_uuid=anchor_uuid))
        session.commit()


def clear_pending(session_id: Optional[str]) -> None:
    if not session_id:
        return
    with Session() as session:
        session.query(PendingRewind).filter(PendingRewind.session_id == session_id).delete()
        session.commit()


async def _rewind_control(cwd: str, session_id: str, user_message_id: str, dry_run: bool) -> dict[str, Any]:
    """The public rewind_files() hides dry_run and the response, so this calls the
    same control channel directly (the TS SDK does expose dryRun)."""
    return await control_requests.on_session(
        cwd,
        session_id,
        {"subtype": "rewind_files", "user_message_id": user_message_id, "dry_run": dry_run},
        enable_file_checkpointing=True,
    )


def _normalize(response: dict[str, Any]) -> dict[str, Any]:
    return {
        "can_rewind": bool(response.get("canRewind")),
        "error": response.get("error"),
        "files_changed": response.get("filesChanged") or [],
        "insertions": response.get("insertions") or 0,
        "deletions": response.get("deletions") or 0,
        "skipped_links": response.get("skippedLinks") or 0,
        "skipped_for_failed_backup": response.get("skippedForFailedBackup") or 0,
    }


async def preview(cwd: str, session_id: str, user_message_id: str) -> dict[str, Any]:
    try:
        return _normalize(await _rewind_control(cwd, session_id, user_message_id, dry_run=True))
    except Exception as exc:
        logger.error(f"rewind preview failed: {type(exc).__name__}: {exc}")
        return _normalize({"error": str(exc)})


async def rewind_code(cwd: str, session_id: str, user_message_id: str) -> dict[str, Any]:
    try:
        return _normalize(await _rewind_control(cwd, session_id, user_message_id, dry_run=False))
    except Exception as exc:
        logger.error(f"rewind failed: {type(exc).__name__}: {exc}")
        return _normalize({"error": str(exc)})
