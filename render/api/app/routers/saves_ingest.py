"""POST /api/paddy/saves-fair — fair goalkeeper-saves prices read off Bookie
Bashing by the Scraper service (scraper/, target parser `bb_saves`), which
writes them as price drop files; Scraper control on the Hub posts them here.
One row is one goalkeeper's "N or more saves" (`side` home | away, `line`
N - 0.5, 1 Dec 2026); a row with no side is the old match total, kept nowhere
and named in `rejected`.

POST /api/paddy/most-prices — Paddy Power's own prices off the Paddy page,
from the Paddy sweep's parser: "most corners / most cards" three-ways and, in
the same batches, each goalkeeper's "N or more saves" (`keeper_saves`).

Key-guarded rather than session-guarded, like /state: the caller is the Hub
on Callum's PC, not a browser. They write to bounded, expiring in-memory stores
(cards/saves.py, cards/most.py) and nothing else — no database, no vendor call.
"""
from typing import Annotated, Literal, Union

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, PrivateAttr, ValidationError, model_validator

from ..cards.most import PaddyMost, store as store_most
from ..cards.saves import (MIN_TEAM_SIMILARITY, FairSaves, PaddyKeeper, complete, store,
                           store_paddy, _parse_time)
from ..normalise import team_similarity
from ..schemas import IngestOut
from ..security import require_key_grant

router = APIRouter()


# The `ingest` grant: SAVES_INGEST_KEY, or an API client granted `ingest`.
require_ingest_key = require_key_grant("ingest", "saves_ingest_key")


class FairSavesIn(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    kickoff: str                       # ISO 8601; UTC if no offset
    team: str | None = Field(default=None, max_length=80)     # the keeper's team, as BB names it
    side: Literal["home", "away"] | None = None                # the keeper's; None: a match total
    line: float = Field(gt=0, lt=40)
    # One keeper's 12 or more saves is a long price; one row past the bound
    # fails the whole post (the Scraper sends nothing past 1000, MAX_FAIR).
    over: float | None = Field(default=None, gt=1, le=1000)
    under: float | None = Field(default=None, gt=1, le=1000)


class SavesBatchIn(BaseModel):
    prices: list[FairSavesIn] = Field(max_length=2000)


@router.post("/saves-fair", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_saves_fair(batch: SavesBatchIn):
    """Store a batch; report what was kept and why anything was not."""
    kept, rejected = [], []
    for p in batch.prices:
        when = _parse_time(p.kickoff)
        pair = complete(p.over, p.under)
        if p.side is None:
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line,
                             "reason": "match total: no longer used"})
        elif when is None:
            rejected.append({"match": f"{p.home} v {p.away}", "reason": "kickoff unreadable"})
        elif pair is None:
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line,
                             "reason": "no fair price, or over/under not a fair pair"})
        else:
            kept.append(FairSaves(p.home, p.away, when, p.side, p.line, *pair, team=p.team or ""))
    store(kept)
    return {"stored": len(kept), "rejected": rejected}


class PaddyMostIn(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    kickoff: str                       # ISO 8601; UTC if no offset
    market: Literal["most_corners", "most_cards"]
    home_price: float = Field(gt=1, lt=100)
    tie_price: float = Field(gt=1, lt=100)
    away_price: float = Field(gt=1, lt=100)


# Paddy's "Goalkeeper To Make N Or More Saves" (cards/saves.py), from the Paddy
# sweep's parser in the same batches as the most rows. A keeper row that fails
# validation is named in `rejected` and never costs the batch its other rows
# (MostBatchIn._keeper_rows_one_by_one); a bad most row is a 422, as before.
class PaddyKeeperIn(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    kickoff: str                       # ISO 8601; UTC if no offset
    market: Literal["keeper_saves"]
    side: Literal["home", "away"]      # the keeper's
    team: str | None = Field(default=None, max_length=80)     # the keeper's team, as Paddy names it
    # "n or more saves": Paddy lists 1..12 (3..10 seen); a little room past it.
    n: int = Field(ge=1, le=15)
    # A keeper's 10+ was seen at 126: the fair's bound, not the most rows'.
    price: float = Field(gt=1, le=1000)


def _row_match(raw: dict) -> str:
    return f"{raw.get('home')} v {raw.get('away')}"


class MostBatchIn(BaseModel):
    prices: list[Annotated[Union[PaddyMostIn, PaddyKeeperIn],
                           Field(discriminator="market")]] = Field(max_length=2000)
    _keeper_rejected: list[dict] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def _keeper_rows_one_by_one(cls, data, handler):
        """Validate each keeper_saves row on its own: one that fails is taken
        out of the list and reported, so the rest of the post stands."""
        rejected = []
        rows = data.get("prices") if isinstance(data, dict) else None
        if isinstance(rows, list) and len(rows) <= 2000:
            kept = []
            for raw in rows:
                if isinstance(raw, dict) and raw.get("market") == "keeper_saves":
                    try:
                        PaddyKeeperIn.model_validate(raw)
                    except ValidationError as exc:
                        err = exc.errors()[0]
                        where = ".".join(str(x) for x in err["loc"]) or "row"
                        rejected.append({"match": _row_match(raw),
                                         "reason": f"saves: {where}: {err['msg']}"})
                        continue
                kept.append(raw)
            data = {**data, "prices": kept}
        batch = handler(data)
        batch._keeper_rejected = rejected
        return batch


def _keeper_problem(p: PaddyKeeperIn) -> str | None:
    """A keeper whose team is not his side's (names compared as the joins
    compare them, never for equality: Paddy's "Betis" is OddsPapi's "Real
    Betis")."""
    if p.team:
        own = p.home if p.side == "home" else p.away
        if team_similarity(p.team, own) < MIN_TEAM_SIMILARITY:
            return f"saves: team {p.team} is not the {p.side} side"
    return None


@router.post("/most-prices", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_most_prices(batch: MostBatchIn):
    """Paddy Power's own prices that OddsPapi does not carry, read off the Paddy
    page by the Scraper: "team to have most corners / most cards", and one
    goalkeeper to make N or more saves. Same key as /saves-fair.

    Payload: {"prices": [...]}, each row one of
    - {"home", "away", "kickoff" (ISO 8601, UTC if no offset), "market":
      "most_corners" | "most_cards", "home_price", "tie_price", "away_price"}:
      kept in cards/most.py; a fixture with a price becomes value rows, one
      without stays a fair-only row;
    - {"home", "away", "kickoff", "market": "keeper_saves", "side": "home" |
      "away", "team", "n", "price"}: kept in cards/saves.py and valued against
      Bookie Bashing's fair for that keeper at line n - 0.5.
    Both are kept in memory for 36h and matched to the sweep's fixtures by team
    names and kickoff day. A row whose kickoff cannot be read, and a keeper row
    that fails validation or whose team is not its side, is named in
    `rejected`; the rest are stored. A most row that fails validation, or an
    unknown market, is a 422 for the post.
    """
    most_kept, keeper_kept, rejected = [], [], list(batch._keeper_rejected)
    for p in batch.prices:
        when = _parse_time(p.kickoff)
        problem = "kickoff unreadable" if when is None else None
        if isinstance(p, PaddyKeeperIn):
            problem = _keeper_problem(p) or problem
            if problem is None:
                keeper_kept.append(PaddyKeeper(p.home, p.away, when, p.side, p.team or "",
                                               p.n, p.price))
        elif problem is None:
            most_kept.append(PaddyMost(p.home, p.away, when, p.market,
                                       p.home_price, p.tie_price, p.away_price))
        if problem:
            rejected.append({"match": f"{p.home} v {p.away}", "reason": problem})
    store_most(most_kept)
    store_paddy(keeper_kept)
    return {"stored": len(most_kept) + len(keeper_kept), "rejected": rejected}
