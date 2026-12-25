"""The segments of a file an app is playing."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from core.responses import LIVE_HEADERS, api_response
from services.media_stream import SEGMENT_TYPE, streams

router = APIRouter(tags=["Media"])


@router.get("/media/streams/{key}/{number}.ts")
def stream_segment(key: str, number: int):
    stream = streams.get(key)
    body = stream.segment(number) if stream else None
    if body is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return Response(body, media_type=SEGMENT_TYPE, headers=LIVE_HEADERS)


@router.delete("/media/streams/{key}")
def stop_stream(key: str):
    streams.stop(key)
    return api_response()
