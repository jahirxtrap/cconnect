from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from core.responses import FILE_HEADERS
from services import remote_files

router = APIRouter(tags=["Remote files"])
_CONTAINED = {"Content-Disposition": "attachment", "Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}


@router.get("/remote-file")
async def remote_file(url: str, request: Request):
    if not remote_files.readable(url):
        raise HTTPException(status_code=400, detail="only http and https files")
    try:
        remote = await remote_files.open_remote(url, request.headers.get("range"))
    except remote_files.NotPublic:
        return RedirectResponse(url, status_code=307)
    if remote is None:
        raise HTTPException(status_code=502, detail="the file could not be reached")
    return StreamingResponse(remote.body, status_code=remote.status, headers={**remote.headers, **FILE_HEADERS, **_CONTAINED})
