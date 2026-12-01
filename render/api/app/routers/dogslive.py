"""/api/dogs-live — live dogs fair prices, relayed from the Hub (`dogslive` grant).

Thin: the store is app/dogslive/. `POST /dogs-live/state` (`ingest_router`) is the Hub's post,
on the `ingest` grant like `/api/2up/bb`, because the Hub's key already holds it and a new key
grant needs Callum to run a command on Render. The two reads (`router`) are the page's, each
behind the `dogslive` grant on the route: `GET /dogs-live/stream`, Server-Sent Events, and
`GET /dogs-live/state`, the same message as JSON for when the stream fails. The stream's guard
(`require_tool_briefly`) closes its database session before the stream starts: a stream stays
open for as long as the page does, and must not hold a pooled connection all that time. Nothing is stored in
the database, nothing is priced here, and nothing here loads a page or places a bet.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..dogslive.store import LiveStore, message, stream_events
from ..schemas import DogsLiveMessage, DogsLivePostOut, DogsLiveStateIn
from ..security import require_tool, require_tool_briefly
from .saves_ingest import require_ingest_key

router = APIRouter(prefix="/dogs-live", tags=["dogslive"])
ingest_router = APIRouter(prefix="/dogs-live", tags=["dogslive"])

KEEPALIVE_S = 15            # a comment line on the stream after this long with nothing new
AHEAD_S = 120               # a post read further ahead of Render's clock than this is refused


def _store(request: Request) -> LiveStore:
    store = getattr(request.app.state, "dogslive", None)
    if store is None:
        store = request.app.state.dogslive = LiveStore()
    return store


@ingest_router.post("/state", response_model=DogsLivePostOut,
                    dependencies=[Depends(require_ingest_key)])
async def post_state(request: Request, body: DogsLiveStateIn):
    """The Hub's latest state, the upcoming races with it: kept in memory with the time it
    arrived, the races in off-time order, replacing the one held, and sent at once to every open
    stream. A state read more than AHEAD_S seconds ahead of Render's clock is refused (422):
    check the Hub's clock."""
    now = datetime.now(timezone.utc)
    if body.priced_at > now + timedelta(seconds=AHEAD_S):
        raise HTTPException(status_code=422, detail=(
            f"priced_at is more than {AHEAD_S}s ahead of Render's clock ({now.isoformat()}): "
            "check the Hub's clock; nothing was kept"))
    state = body.model_dump()
    state["races"].sort(key=lambda r: (r["off"], r["track"], r["id"]))
    kept = _store(request).put(state, now)
    return DogsLivePostOut(received_at=kept["received_at"])


@router.get("/state", response_model=DogsLiveMessage,
            dependencies=[Depends(require_tool("dogslive"))])
def get_state(request: Request):
    """The latest state (null before the Hub's first post since Render started) and Render's
    clock. The page's fallback when the stream fails."""
    state, _ = _store(request).latest()
    return message(state)


@router.get("/stream", response_class=StreamingResponse, response_model=None,
            dependencies=[Depends(require_tool_briefly("dogslive"))],
            responses={200: {"content": {"text/event-stream": {}},
                             "description": "Server-Sent Events: each `data:` line is the "
                                            "DogsLiveMessage of GET /api/dogs-live/state"}})
async def get_stream(request: Request):
    """Server-Sent Events: the current state on connect, each new state as it arrives, and a
    comment line every KEEPALIVE_S seconds with nothing new."""
    return StreamingResponse(
        stream_events(_store(request), request.is_disconnected, KEEPALIVE_S),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
