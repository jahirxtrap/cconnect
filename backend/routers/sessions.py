"""Browse Claude Code projects and session transcripts."""

import asyncio

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from core.config import COLORS
from core.responses import api_response, fixed_response
from services import categories as categories_service
from services import chat_list, chat_terminal, control_requests, finding_changes
from services import projects as projects_service
from services import rewind as rewind_service
from services import sessions as sessions_service
from services import trash as trash_service
from services.event_rows import page
from services.live_sessions import registry
from services.tool_calls import READ_PART, SVG_TYPE

router = APIRouter(tags=["Sessions"])
SVG_POLICY = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"


class RenameBody(BaseModel):
    project: str
    title: str


class ProjectBody(BaseModel):
    project: str
    account: str = ""


class ColorBody(BaseModel):
    project: str
    color: str


class MoveBody(BaseModel):
    project: str
    cwd: str


class CategoryBody(BaseModel):
    name: str | None = None
    color: str | None = None
    index: int | None = None
    project_key: str | None = None


class PlacementBody(BaseModel):
    category_id: str | None = None
    index: int | None = None


class NewProjectBody(BaseModel):
    path: str
    name: str | None = None


class ProjectNameBody(BaseModel):
    name: str
    path: str | None = None


@router.get("/sessions/categories")
def list_categories():
    return api_response(data=categories_service.snapshot())


@router.post("/sessions/categories")
async def create_category(body: CategoryBody):
    if body.color and body.color not in COLORS:
        raise HTTPException(status_code=400, detail="invalid color")
    try:
        created = categories_service.create_category(body.name or "", body.color, body.project_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    chat_list.hub.publish([{"type": "category_changed", "category": created}])
    return api_response(data=created)


@router.patch("/sessions/categories/{category_id}")
async def update_category(category_id: str, body: CategoryBody):
    if body.color and body.color not in COLORS:
        raise HTTPException(status_code=400, detail="invalid color")
    try:
        updated = categories_service.update_category(
            category_id, body.name, body.color, body.index, body.project_key
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=404, detail="category not found")
    chat_list.hub.publish([{"type": "category_changed", "category": updated}])
    return api_response(data=updated)


@router.delete("/sessions/categories/{category_id}")
async def delete_category(category_id: str):
    if not categories_service.delete_category(category_id):
        raise HTTPException(status_code=404, detail="category not found")
    chat_list.hub.publish([{"type": "category_removed", "category_id": category_id}])
    return api_response(message="deleted")


@router.post("/sessions/{session_id}/category")
async def place_session(session_id: str, body: PlacementBody):
    try:
        placement = categories_service.place_session(session_id, body.category_id, body.index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    chat_list.hub.publish([{"type": "placement_changed", "placement": placement}])
    return api_response(data=placement)


class OrderBody(BaseModel):
    session_ids: list[str]


@router.post("/sessions/order")
async def seed_order(body: OrderBody):
    """Placements for the chats that never had one, in the order the client is showing them."""
    created = categories_service.seed_order(body.session_ids)
    if created:
        chat_list.hub.publish([{"type": "placement_changed", "placement": item} for item in created])
    return api_response(data=created)


@router.get("/sessions/trash")
def list_trash():
    return api_response(data={"enabled": trash_service.enabled(), "items": trash_service.snapshot()})


@router.post("/sessions/trash/{session_id}/restore")
async def restore_trashed(session_id: str):
    project_key = trash_service.restore(session_id)
    if project_key is None:
        raise HTTPException(status_code=404, detail="not in the trash")
    await chat_list.hub.resync()
    placement = categories_service.placement_of(session_id)
    if placement:
        chat_list.hub.publish([{"type": "placement_changed", "placement": placement}])
    return api_response(data={"project_key": project_key})


@router.delete("/sessions/trash/{session_id}")
def purge_trashed(session_id: str):
    if not trash_service.purge(session_id):
        raise HTTPException(status_code=404, detail="not in the trash")
    return api_response(message="deleted")


@router.delete("/sessions/trash")
def empty_trash():
    return api_response(data={"removed": trash_service.purge_all()}, message="deleted")


@router.post("/sessions/projects")
async def add_project(body: NewProjectBody):
    try:
        created = projects_service.register(body.path, body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await chat_list.hub.resync_projects()
    return api_response(data=created)


@router.patch("/sessions/projects/{project_key}")
async def rename_project(project_key: str, body: ProjectNameBody):
    try:
        renamed = projects_service.rename(project_key, body.name, body.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if renamed is None:
        raise HTTPException(status_code=404, detail="project not found")
    await chat_list.hub.resync()
    return api_response(data=renamed)


@router.delete("/sessions/projects/{project_key}")
async def delete_project(project_key: str):
    try:
        removed = await sessions_service.discard_project(project_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    registered = projects_service.forget(project_key)
    if removed is None and not registered:
        raise HTTPException(status_code=404, detail="project not found")
    await chat_list.hub.resync()
    return api_response(data={"removed": removed or []}, message="deleted")


@router.delete("/sessions/projects/{project_key}/listing")
async def remove_project(project_key: str, path: str):
    projects_service.remove(project_key, path)
    await chat_list.hub.resync_projects()
    return api_response(message="removed")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, project: str):
    try:
        deleted = await sessions_service.discard_session(project, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="session not found")
    return api_response(message="deleted")


@router.post("/sessions/{session_id}/resident/close")
async def close_resident(session_id: str):
    if await chat_terminal.close_held(session_id):
        return api_response(message="closed")
    session = registry.get_by_session(session_id)
    if session is None or not session.resident_alive:
        raise HTTPException(status_code=404, detail="no persistent session")
    await session.release_resident("closed from the app")
    return api_response(message="closed")


@router.delete("/sessions/{session_id}/scheduled/{prompt_id}")
async def cancel_scheduled(session_id: str, prompt_id: str):
    session = registry.get_by_session(session_id)
    if session is None or not session.resident_alive:
        raise HTTPException(status_code=404, detail="no persistent session")
    if not await session.unschedule(prompt_id):
        raise HTTPException(status_code=502, detail="Claude Code did not cancel it")
    return api_response(message="cancelled")


@router.post("/sessions/{session_id}/rename")
async def rename_session(session_id: str, body: RenameBody):
    try:
        renamed = await sessions_service.rename_session(body.project, session_id, body.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not renamed:
        raise HTTPException(status_code=404, detail="session not found")
    return api_response(message="renamed")


@router.post("/sessions/{session_id}/move")
async def move_session(session_id: str, body: MoveBody):
    try:
        target_key = await sessions_service.move_session(body.project, session_id, body.cwd)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if target_key is None:
        raise HTTPException(status_code=404, detail="session not found")
    await chat_list.hub.resync()
    return api_response(data={"project_key": target_key, "path": body.cwd}, message="moved")


@router.post("/sessions/{session_id}/auto-rename")
async def auto_rename_session(session_id: str, body: ProjectBody):
    try:
        title = await sessions_service.auto_generate_title(body.project, session_id, body.account)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not title:
        raise HTTPException(status_code=404, detail="session not found or empty")
    return api_response(data={"title": title})


@router.post("/sessions/{session_id}/color")
def set_session_color(session_id: str, body: ColorBody):
    if body.color and body.color not in COLORS:
        raise HTTPException(status_code=400, detail="invalid color")
    try:
        updated = sessions_service.set_session_color(body.project, session_id, body.color)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="session not found")
    return api_response(message="updated")


class ForkBody(BaseModel):
    project: str
    up_to: str | None = None
    title: str | None = None


@router.post("/sessions/{session_id}/fork")
async def fork_session(session_id: str, body: ForkBody):
    if not await registry.quiet(session_id):
        raise HTTPException(status_code=409, detail="session is working")
    try:
        forked = await asyncio.to_thread(sessions_service.fork_session, body.project, session_id, body.up_to, body.title)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if forked is None:
        raise HTTPException(status_code=404, detail="session not found")
    await chat_list.hub.resync()
    return api_response(data=forked)


class RewindPreviewBody(BaseModel):
    project: str
    user_message_id: str


class RewindBody(BaseModel):
    project: str
    user_message_id: str
    rewind_id: str
    mode: str


def _session_cwd(project: str, session_id: str) -> str:
    cwd = sessions_service.session_cwd(project, session_id)
    if not cwd:
        raise HTTPException(status_code=404, detail="session not found")
    return cwd


@router.post("/sessions/{session_id}/export")
async def export_session(session_id: str, body: ProjectBody):
    if not await registry.quiet(session_id):
        raise HTTPException(status_code=409, detail="session is working")
    exported = await control_requests.on_session(_session_cwd(body.project, session_id), session_id, {"subtype": control_requests.EXPORT})
    if not exported.get("text"):
        raise HTTPException(status_code=502, detail="Claude Code gave no export")
    filename = await asyncio.to_thread(sessions_service.export_filename, body.project, session_id)
    return api_response(data={"text": exported["text"], "filename": filename or exported.get("default_filename")})


@router.get("/sessions/{session_id}/times")
def get_session_times(session_id: str, project: str, trashed: bool = False):
    if not trashed:
        project = sessions_service.newest_project_key(session_id, project)
    try:
        return api_response(data={"times": sessions_service.message_times(project, session_id, trashed)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/sessions/{session_id}/checkpoints")
def get_session_checkpoints(session_id: str, project: str, until: str | None = None):
    project = sessions_service.newest_project_key(session_id, project)
    try:
        return api_response(data=sessions_service.list_checkpoints(project, session_id, until))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/sessions/{session_id}/findings/{call}/{index}/change")
def get_finding_change(session_id: str, call: str, index: int, project: str):
    project = sessions_service.newest_project_key(session_id, project)
    try:
        return api_response(data=finding_changes.change_of(project, session_id, call, index))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/sessions/{session_id}/rewind/preview")
async def rewind_preview(session_id: str, body: RewindPreviewBody):
    cwd = _session_cwd(body.project, session_id)
    return api_response(data=await rewind_service.preview(cwd, session_id, body.user_message_id))


@router.post("/sessions/{session_id}/rewind")
async def rewind_session(session_id: str, body: RewindBody):
    if body.mode not in ("both", "conversation"):
        raise HTTPException(status_code=400, detail="invalid mode")
    cwd = _session_cwd(body.project, session_id)
    result: dict = {"can_rewind": True}
    if body.mode == "both":
        result = await rewind_service.rewind_code(cwd, session_id, body.user_message_id)
        if not result.get("can_rewind"):
            raise HTTPException(status_code=409, detail=result.get("error") or "cannot rewind files")
    rewind_service.set_pending(session_id, body.rewind_id)
    chat_list.hub.refresh_session(session_id)
    return api_response(data=result)


@router.delete("/sessions/{session_id}/rewind")
def cancel_rewind(session_id: str):
    rewind_service.clear_pending(session_id)
    chat_list.hub.refresh_session(session_id)
    return api_response(message="rewind cancelled")


def _session_media(request: Request, session_id: str, message_uuid: str, index: int, part: int | str | None, project: str, trashed: bool):
    try:
        answer = fixed_response(
            request,
            f"{session_id}-{message_uuid}-{index}-{part}",
            lambda: sessions_service.get_message_media(project, session_id, message_uuid, index, trashed, part),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if answer is None:
        raise HTTPException(status_code=404, detail="media not found")
    if answer.media_type == SVG_TYPE:
        answer.headers["Content-Security-Policy"] = SVG_POLICY
    return answer


@router.get("/sessions/{session_id}/images/{message_uuid}/{index}")
def get_session_image(request: Request, session_id: str, message_uuid: str, index: int, project: str, trashed: bool = False):
    return _session_media(request, session_id, message_uuid, index, None, project, trashed)


@router.get(f"/sessions/{{session_id}}/media/{{message_uuid}}/{{index}}/{READ_PART}")
def get_read_media(request: Request, session_id: str, message_uuid: str, index: int, project: str, trashed: bool = False):
    return _session_media(request, session_id, message_uuid, index, READ_PART, project, trashed)


@router.get("/sessions/{session_id}/media/{message_uuid}/{index}/{part}")
def get_result_media(request: Request, session_id: str, message_uuid: str, index: int, part: int, project: str, trashed: bool = False):
    return _session_media(request, session_id, message_uuid, index, part, project, trashed)


@router.get("/sessions/{session_id}/messages")
def get_session_messages(
    session_id: str,
    project: str,
    limit: int = 200,
    before_index: int | None = None,
    simple: bool | None = None,
    thinking: str | None = None,
    tool_use: str | None = None,
    file_change: str | None = None,
    hooks: str | None = None,
    notices: str | None = None,
    compact: str | None = None,
    tokens: bool | None = None,
    timings: bool | None = None,
    trashed: bool = False,
    until: str | None = None,
):
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=400, detail="invalid limit")
    if not trashed:
        project = sessions_service.newest_project_key(session_id, project)
    prefs = {
        "simple": simple,
        "thinking": thinking,
        "tool_use": tool_use,
        "file_change": file_change,
        "hooks": hooks,
        "notices": notices,
        "compact": compact,
        "tokens": tokens,
        "timings": timings,
    }
    try:
        items, earlier = sessions_service.session_segment(project, session_id, prefs, trashed, until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    cut = None if trashed or until else registry.committed_cut(session_id)
    if cut is not None:
        items = items[:sessions_service.committed_index(items, prefs, *cut)]
    rows, start = page(items, before_index, limit)
    context_tokens, cache = sessions_service.closing_usage(project, session_id, trashed)
    return api_response(data={
        "items": rows,
        "total": len(items),
        "start_index": start,
        "has_more": start > 0,
        "earlier": earlier,
        "project": project,
        "context_tokens": context_tokens,
        "cache": cache,
        "media_bytes": sessions_service.carried_media(project, session_id, trashed),
        "prompts": None if before_index is not None or until else sessions_service.user_prompts(items),
        "earlier_prompts": sessions_service.user_prompts(items[:start]),
    })
