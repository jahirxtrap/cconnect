from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from core.responses import contained_response
from services import remote_files

router = APIRouter(tags=["Remote files"])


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
    return contained_response(remote.body, remote.status, remote.headers)
