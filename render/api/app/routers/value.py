"""GET /api/value — what value is on offer right now, across every tool.

Grant `value` (or "*") sees every shared source; any tool grant sees that
tool's rows only. Finder is a private source: only its own grant reads it, and
only at /api/value/finder, never in the combined feed. The logic is app/value/service.py; this router only resolves who
is asking and reads the query. Read-only: nothing here places a bet.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import ValueFeedOut
from ..cards.feed import OWNER_MARKETS
from ..security import is_admin, user_permissions
from ..value import service

router = APIRouter(prefix="/value", tags=["value"])


def _feed(request: Request, db: Session, sources, min_edge, kickoff_within_hours, bookmaker,
          perms: str = ""):
    now = datetime.now(timezone.utc)
    rows, errors = service.collect(
        sources, db=db,
        cards_client=getattr(request.app.state, "cards_client", None),
        twoup_feed=getattr(request.app.state, "twoup_feed", None),
        min_edge=min_edge, kickoff_within_hours=kickoff_within_hours,
        bookmaker=bookmaker, now=now,
    )
    if not is_admin(perms):
        # Paddy's saves and team fouls are Callum's alone (cards/feed.py).
        rows = [r for r in rows if not (r.source == "paddy" and r.market in OWNER_MARKETS)]
    return ValueFeedOut(generated_at=now, sources=[s.name for s in sources],
                        errors=errors, selections=rows)


MIN_EDGE = Query(default=None, ge=-0.5, le=10,
                 description="Rows with edge >= this. Omitted: edge > 0.")
WITHIN = Query(default=None, gt=0, le=24 * 14,
               description="Only selections kicking off within this many hours.")
BOOKMAKER = Query(default=None, max_length=40,
                  description="paddypower | bet365 | williamhill")


@router.get("", response_model=ValueFeedOut)
def get_value(
    request: Request,
    min_edge: float | None = MIN_EDGE,
    kickoff_within_hours: float | None = WITHIN,
    bookmaker: str | None = BOOKMAKER,
    perms: str = Depends(user_permissions),
    db: Session = Depends(get_db),
):
    """Every value selection this caller may see, best edge first. A private
    source (finder) is never part of it: read it at /api/value/{source}."""
    sources = service.visible_sources(perms)
    if not sources:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    shared = [s for s in sources if not s.private]
    return _feed(request, db, shared, min_edge, kickoff_within_hours, bookmaker, perms)


@router.get("/{source}", response_model=ValueFeedOut)
def get_value_for(
    source: str,
    request: Request,
    min_edge: float | None = MIN_EDGE,
    kickoff_within_hours: float | None = WITHIN,
    bookmaker: str | None = BOOKMAKER,
    perms: str = Depends(user_permissions),
    db: Session = Depends(get_db),
):
    """One source's value selections (paddy | scorers | coupon | 2up | finder;
    finder only with the `finder` grant, never the `value` grant)."""
    if source not in service.BY_NAME or not service.source_enabled(service.BY_NAME[source]):
        raise HTTPException(status_code=404, detail=f"Unknown source: {source}")
    allowed = [s for s in service.visible_sources(perms) if s.name == source]
    if not allowed:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return _feed(request, db, allowed, min_edge, kickoff_within_hours, bookmaker, perms)
