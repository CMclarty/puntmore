"""POST /api/paddy/saves-fair — fair goalkeeper-saves prices read off Bookie
Bashing by the Scraper service (scraper/: the parser `bb_saves_coupon`, off
the Betbuilder Coupon, or `bb_saves`, off the bet builder, the fallback),
which writes them as price drop files; Scraper control on the Hub posts them
here unchanged. One row is one goalkeeper's "N or more saves" (`side` home |
away, `line` N - 0.5, 1 Dec 2026); a row with no side is the old match total,
kept nowhere and named in `rejected`. A row may carry `fresh_at` (ISO 8601,
UTC if no offset): when the fair was made. The fair is then aged from it,
not from the post (cards/saves.py, FRESHNESS); one that cannot be read is
named in `rejected`. Without it a fair is aged from its post, as before.

POST /api/paddy/fouls-fair — fair team-fouls prices (2 Dec 2026; Callum: "in
addition to the saves bets, same process but for team fouls"), the saves
fairs' route for the other market: one row is one team's "N or more fouls"
(`side` home | away, the team committing them; `line` N - 0.5, the saves'
convention), with the same `fresh_at` ageing and the same refusals, into
cards/fouls.py's own store. A row with no side is refused ("no side").

POST /api/paddy/sot-fair — fair team shots-on-target prices (10 Dec 2026;
Callum, 2 Dec 2026: "Add team shots and team shots on targets to the paddy
tracker as before"), the fouls fairs' route and rules for the third market:
one row is one team's "N or more shots on target" (`side` home | away, the
team having them; `line` N - 0.5), into cards/sot.py's own store.

POST /api/paddy/team-fair: both of those in one post (14 Dec 2026): the
Scraper's `bb_team_stats` job reads team fouls and team shots on target off
Bookie Bashing's bet builder, and a job has one `post`. Each row is the fouls
or SOT fair row plus `market` ("fouls" | "sot"), checked and stored by that
market's own route's rules into its own store; a row that fails, an unknown
or missing `market` included, is named in `rejected` (its reason starting
with the market) and the rest are stored. /fouls-fair and /sot-fair stay.

POST /api/paddy/most-prices — Paddy Power's own prices off the Paddy page,
from the Paddy sweep's parser: "most corners / most cards" three-ways and, in
the same batches, each goalkeeper's "N or more saves" (`keeper_saves`) and
each team's "N or more fouls" (`team_fouls`) and "N or more shots on target"
(`team_sot`), and each team's three WOPs (`wop`, 12 Dec 2026), held for a
fair that has no route yet (cards/wop.py). Those rows may carry `fresh_at`,
when the Scraper read the price (14 Dec 2026): aged from it, as a fair is.

Key-guarded rather than session-guarded, like /state: the caller is the Hub
on Callum's PC, not a browser. They write to bounded, expiring in-memory stores
(cards/saves.py, cards/fouls.py, cards/sot.py, cards/wop.py, cards/most.py) and nothing else: no database, no vendor call.
"""
from typing import Annotated, Literal, Union

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, PrivateAttr, ValidationError, model_validator

from ..cards import fouls, sot, wop
from ..cards.most import PaddyMost, store as store_most
from ..cards.saves import FairSaves, PaddyKeeper, complete, store, store_paddy, _parse_time
from ..schemas import IngestOut
from ..security import require_key_grant
from ..twoup.tracker import selection_agrees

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
    fresh_at: str | None = Field(default=None, max_length=40)    # when the fair was made; ISO 8601


# Rows per post, either route: 72 hours of games at two keepers and about
# eight lines each, plus the most rows, with room to spare. A longer list is a
# 422 for the post.
MAX_BATCH_ROWS = 10000


class SavesBatchIn(BaseModel):
    prices: list[FairSavesIn] = Field(max_length=MAX_BATCH_ROWS)


class FairFoulsIn(FairSavesIn):
    """One team's fair "N or more fouls": `team` and `side` the team
    committing them, `line` N - 0.5 (as the saves fairs), `over` the fair
    decimal (`under` optional: the complement when absent), `fresh_at` when
    the fair was made. The bounds are the saves fairs'."""


class FoulsBatchIn(BaseModel):
    prices: list[FairFoulsIn] = Field(max_length=MAX_BATCH_ROWS)


class FairSotIn(FairSavesIn):
    """One team's fair "N or more shots on target": `team` and `side` the team
    having them, `line` N - 0.5 (as the saves and fouls fairs), `over` the fair
    decimal (`under` optional: the complement when absent), `fresh_at` when
    the fair was made. The bounds are the saves fairs'."""


class SotBatchIn(BaseModel):
    prices: list[FairSotIn] = Field(max_length=MAX_BATCH_ROWS)


def _team_problem(team: str | None, side: str, home: str, away: str) -> str | None:
    """A keeper whose team is not his side's: it must clear the join's floor
    against its own side and score strictly higher there than against the
    other (2-Up's `selection_agrees`), so a derby row the wrong way round
    ("Manchester City" as the away side of City v United, 0.81 against
    United) is refused. Never equality: Paddy's "Betis" is "Real Betis"."""
    if team and not selection_agrees(team, side, home, away):
        return f"team {team} is not the {side} side"
    return None


def _fair_rows(rows: list[FairSavesIn], no_side: str) -> tuple[list[FairSaves], list[dict]]:
    """A fairs post's rows, kept or refused one by one, with the reason; the
    saves' and the fouls' alike (`no_side`: the reason a row without one gets)."""
    kept, rejected = [], []
    for p in rows:
        when = _parse_time(p.kickoff)
        pair = complete(p.over, p.under)
        made = _parse_time(p.fresh_at) if p.fresh_at is not None else None
        if p.side is None:
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line, "reason": no_side})
        elif problem := _team_problem(p.team, p.side, p.home, p.away):
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line, "reason": problem})
        elif when is None:
            rejected.append({"match": f"{p.home} v {p.away}", "reason": "kickoff unreadable"})
        elif p.fresh_at is not None and made is None:
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line, "reason": "fresh_at unreadable"})
        elif pair is None:
            rejected.append({"match": f"{p.home} v {p.away}", "line": p.line,
                             "reason": "no fair price, or over/under not a fair pair"})
        else:
            kept.append(FairSaves(p.home, p.away, when, p.side, p.line, *pair, team=p.team or "",
                                  made=made))
    return kept, rejected


@router.post("/saves-fair", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_saves_fair(batch: SavesBatchIn):
    """Store a batch; report what was kept and why anything was not."""
    kept, rejected = _fair_rows(batch.prices, "match total: no longer used")
    store(kept)
    return {"stored": len(kept), "rejected": rejected}


@router.post("/fouls-fair", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_fouls_fair(batch: FoulsBatchIn):
    """Bookie Bashing's fair for one team to commit N or more fouls, the
    saves fairs' contract and rules (above), into cards/fouls.py's store.

    Payload: {"prices": [{"home", "away", "kickoff" (ISO 8601, UTC if no
    offset), "team", "side": "home" | "away", "line": N - 0.5, "over": the
    fair decimal, "under" (optional), "fresh_at" (optional, ISO 8601: when
    the fair was made; the fair is aged from it)}]}. Refused row by row, the
    rest stored: no side, a team that is not its side, an unreadable kickoff
    or fresh_at, no fair pair. A row past the schema's bounds is a 422."""
    kept, rejected = _fair_rows(batch.prices, "no side: a team's line is needed")
    fouls.store(kept)
    return {"stored": len(kept), "rejected": rejected}


@router.post("/sot-fair", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_sot_fair(batch: SotBatchIn):
    """Bookie Bashing's fair for one team to have N or more shots on target,
    the fouls fairs' contract and rules (above), into cards/sot.py's store.

    Payload: {"prices": [{"home", "away", "kickoff" (ISO 8601, UTC if no
    offset), "team", "side": "home" | "away", "line": N - 0.5, "over": the
    fair decimal, "under" (optional), "fresh_at" (optional, ISO 8601: when
    the fair was made; the fair is aged from it)}]}. Refused row by row, the
    rest stored: no side, a team that is not its side, an unreadable kickoff
    or fresh_at, no fair pair. A row past the schema's bounds is a 422."""
    kept, rejected = _fair_rows(batch.prices, "no side: a team's line is needed")
    sot.store(kept)
    return {"stored": len(kept), "rejected": rejected}


class TeamFairIn(FairSavesIn):
    """One team's fair "N or more" fouls or shots on target, for
    /paddy/team-fair: a fouls or SOT fair row and its `market`."""
    market: Literal["fouls", "sot"]


# /paddy/team-fair's markets: each to its own store, by the route's own rules.
_TEAM_FAIR_STORES = {"fouls": fouls.store, "sot": sot.store}


class TeamFairBatchIn(BaseModel):
    """Rows validated one by one: a row that fails (or names no known
    `market`, or is not an object) is taken out and reported, never costing
    the post its other rows; the list itself over MAX_BATCH_ROWS is a 422."""
    prices: list[TeamFairIn] = Field(max_length=MAX_BATCH_ROWS)
    _rejected: list[dict] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def _rows_one_by_one(cls, data, handler):
        rejected = []
        rows = data.get("prices") if isinstance(data, dict) else None
        if isinstance(rows, list) and len(rows) <= MAX_BATCH_ROWS:
            kept = []
            for raw in rows:
                if not isinstance(raw, dict):
                    rejected.append({"match": "?", "reason": "not a row"})
                    continue
                market = raw.get("market")
                if not isinstance(market, str) or market not in _TEAM_FAIR_STORES:
                    rejected.append({"match": _row_match(raw), "reason": f"unknown market {str(market)[:40]}"})
                    continue
                try:
                    TeamFairIn.model_validate(raw)
                except ValidationError as exc:
                    err = exc.errors()[0]
                    where = ".".join(str(x) for x in err["loc"]) or "row"
                    rejected.append({"match": _row_match(raw), "reason": f"{market}: {where}: {err['msg']}"})
                    continue
                kept.append(raw)
            data = {**data, "prices": kept}
        batch = handler(data)
        batch._rejected = rejected
        return batch


@router.post("/team-fair", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_team_fair(batch: TeamFairBatchIn):
    """Bookie Bashing's fairs for one team's "N or more" fouls and shots on
    target in one post (14 Dec 2026): the Scraper's `bb_team_stats` job reads
    both off the bet builder and a job has one `post`. Each row is a
    /fouls-fair or /sot-fair row with `"market": "fouls" | "sot"`, and goes
    to that market's store by that route's rules (`_fair_rows`).

    Payload: {"prices": [{"market", "home", "away", "kickoff" (ISO 8601, UTC
    if no offset), "team", "side": "home" | "away", "line": N - 0.5, "over":
    the fair decimal, "under" (optional), "fresh_at" (optional, ISO 8601:
    when the fair was made; the fair is aged from it)}]}. Refused row by row,
    the rest stored: a row that is not an object, with no known market, past
    the schema's bounds, with no side, a team that is not its side, an
    unreadable kickoff or fresh_at, or no fair pair. Only a list over
    MAX_BATCH_ROWS is a 422."""
    rejected = list(batch._rejected)
    stored = 0
    for market, store_market in _TEAM_FAIR_STORES.items():
        kept, refused = _fair_rows([p for p in batch.prices if p.market == market],
                                   "no side: a team's line is needed")
        store_market(kept)
        stored += len(kept)
        rejected.extend({**r, "reason": f"{market}: {r['reason']}"} for r in refused)
    return {"stored": stored, "rejected": rejected}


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
    fresh_at: str | None = Field(default=None, max_length=40)    # when the Scraper read it; ISO 8601


# Paddy's "Team To Commit N Or More Fouls" (cards/fouls.py), one row per team
# and N, from the same parser in the same batches: a keeper row's rules.
class PaddyFoulsIn(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    kickoff: str                       # ISO 8601; UTC if no offset
    market: Literal["team_fouls"]
    side: Literal["home", "away"]      # the team's
    team: str | None = Field(default=None, max_length=80)     # the team, as Paddy names it
    # "n or more fouls": 8..16 seen on 2 Dec 2026; room either side.
    n: int = Field(ge=1, le=30)
    price: float = Field(gt=1, le=1000)
    fresh_at: str | None = Field(default=None, max_length=40)    # when the Scraper read it; ISO 8601


# Paddy's "Team To Have N Or More Shots On Target" (cards/sot.py), one row per
# team and N, from the same parser in the same batches: a fouls row's rules
# and bounds (n 1..30; 3..15 listed on 9 Dec 2026).
class PaddySotIn(PaddyFoulsIn):
    market: Literal["team_sot"]


# Paddy's WOPs (cards/wop.py; the register, 12 Dec 2026): one row per team and
# WOP, from the same parser in the same batches, refused row by row as a keeper
# row is. `side` and `team` are the team scoring and winning the corners.
class PaddyWopIn(BaseModel):
    home: str = Field(min_length=1, max_length=80)
    away: str = Field(min_length=1, max_length=80)
    kickoff: str                       # ISO 8601; UTC if no offset
    market: Literal["wop"]
    side: Literal["home", "away"]
    team: str | None = Field(default=None, max_length=80)     # the team, as Paddy names it
    wop: Literal["1g5c", "2g6c", "1g5c2k"]                   # cards/wop.py's WOPS
    price: float = Field(gt=1, le=1000)
    fresh_at: str | None = Field(default=None, max_length=40)    # when the Scraper read it; ISO 8601


# The per-team rows: validated one by one, a failure named with this prefix.
_PER_TEAM_ROWS = {"keeper_saves": (PaddyKeeperIn, "saves"), "team_fouls": (PaddyFoulsIn, "fouls"),
                  "team_sot": (PaddySotIn, "sot")}
# Every row validated one by one: the per-team rows and the WOPs.
_ONE_BY_ONE = {**_PER_TEAM_ROWS, "wop": (PaddyWopIn, "wop")}


def _row_match(raw: dict) -> str:
    return f"{raw.get('home')} v {raw.get('away')}"


class MostBatchIn(BaseModel):
    prices: list[Annotated[Union[PaddyMostIn, PaddyKeeperIn, PaddyFoulsIn, PaddySotIn, PaddyWopIn],
                           Field(discriminator="market")]] = Field(max_length=MAX_BATCH_ROWS)
    _rejected: list[dict] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def _rows_one_by_one(cls, data, handler):
        """Only a most row can refuse the post (a 422, as before keeper rows
        existed; any `market` starting `most_` counts). A keeper_saves,
        team_fouls, team_sot or wop row is validated on its own, and one that fails is taken out and reported; so
        is a row with any other `market`, or none, or one that is not an
        object. The rest of the post stands."""
        rejected = []
        origin = None            # kept row -> its index in the post
        rows = data.get("prices") if isinstance(data, dict) else None
        if isinstance(rows, list) and len(rows) <= MAX_BATCH_ROWS:
            kept, origin = [], []
            for i, raw in enumerate(rows):
                if not isinstance(raw, dict):
                    rejected.append({"match": "?", "reason": "not a row"})
                    continue
                market = raw.get("market")
                if isinstance(market, str) and market.startswith("most_"):
                    kept.append(raw)
                    origin.append(i)
                elif market in _ONE_BY_ONE:
                    model, what = _ONE_BY_ONE[market]
                    try:
                        model.model_validate(raw)
                    except ValidationError as exc:
                        err = exc.errors()[0]
                        where = ".".join(str(x) for x in err["loc"]) or "row"
                        rejected.append({"match": _row_match(raw),
                                         "reason": f"{what}: {where}: {err['msg']}"})
                        continue
                    kept.append(raw)
                    origin.append(i)
                else:
                    rejected.append({"match": _row_match(raw),
                                     "reason": f"unknown market {market}"})
            data = {**data, "prices": kept}
        try:
            batch = handler(data)
        except ValidationError as exc:
            if origin is None:
                raise
            # A most row's 422 names its place in the POST, not in the
            # filtered list the handler saw.
            raise ValidationError.from_exception_data(exc.title, [
                {"type": e["type"], "input": e["input"],
                 "loc": _original_loc(e["loc"], origin),
                 **({"ctx": e["ctx"]} if "ctx" in e else {})}
                for e in exc.errors(include_url=False)]) from None
        batch._rejected = rejected
        return batch


def _original_loc(loc: tuple, origin: list[int]) -> tuple:
    if len(loc) > 1 and loc[0] == "prices" and isinstance(loc[1], int) and loc[1] < len(origin):
        return ("prices", origin[loc[1]], *loc[2:])
    return loc


@router.post("/most-prices", response_model=IngestOut, dependencies=[Depends(require_ingest_key)])
def post_most_prices(batch: MostBatchIn):
    """Paddy Power's own prices that OddsPapi does not carry, read off the Paddy
    page by the Scraper: "team to have most corners / most cards", one
    goalkeeper to make N or more saves, one team to commit N or more fouls,
    one team to have N or more shots on target, and one team's WOP. Same key
    as /saves-fair.

    Payload: {"prices": [...]}, each row one of
    - {"home", "away", "kickoff" (ISO 8601, UTC if no offset), "market":
      "most_corners" | "most_cards", "home_price", "tie_price", "away_price"}:
      kept in cards/most.py; a fixture with a price becomes value rows, one
      without stays a fair-only row;
    - {"home", "away", "kickoff", "market": "keeper_saves", "side": "home" |
      "away", "team", "n", "price"}: kept in cards/saves.py and valued against
      Bookie Bashing's fair for that keeper at line n - 0.5;
    - {"home", "away", "kickoff", "market": "team_fouls", "side", "team", "n",
      "price"}: the same for one team's fouls, kept in cards/fouls.py;
    - {"home", "away", "kickoff", "market": "team_sot", "side", "team", "n",
      "price"}: the same for one team's shots on target, kept in cards/sot.py;
    - {"home", "away", "kickoff", "market": "wop", "side", "team", "wop":
      "1g5c" | "2g6c" | "1g5c2k", "price"}: one team's WOP, kept in
      cards/wop.py (no fair route yet, so no row comes of it).
    All but the WOPs are matched to the sweep's fixtures by team names and kickoff day.
    Most rows are kept 36 h; a keeper price is priced only while under 15
    minutes old (cards/saves.py), so the Scraper resends them. A keeper,
    fouls, SOT or WOP row may carry "fresh_at" (ISO 8601, UTC if no offset):
    when the Scraper read the price; it is then aged from that, never from a
    later post (14 Dec 2026), and one that cannot be read refuses the row. Rejected row by
    row, the rest stored: an unreadable kickoff; a keeper row that fails
    validation or whose team is not its side (a fouls, SOT or WOP row likewise); a row
    with any other `market`.
    A most row that fails validation is a 422 for the post, as is a list over
    MAX_BATCH_ROWS.
    """
    most_kept, rejected = [], list(batch._rejected)
    team_kept = {what: [] for _, what in _ONE_BY_ONE.values()}     # saves | fouls | sot | wop
    for p in batch.prices:
        when = _parse_time(p.kickoff)
        problem = "kickoff unreadable" if when is None else None
        if p.market == "wop" or p.market in _PER_TEAM_ROWS:
            what = "wop" if p.market == "wop" else _PER_TEAM_ROWS[p.market][1]
            made = _parse_time(p.fresh_at) if p.fresh_at is not None else None
            team = _team_problem(p.team, p.side, p.home, p.away)
            problem = (f"{what}: {team}" if team else None) or problem or (
                f"{what}: fresh_at unreadable" if p.fresh_at is not None and made is None else None)
            if problem is None and p.market == "wop":
                team_kept["wop"].append(wop.PaddyWop(p.home, p.away, when, p.side, p.team or "",
                                                     p.wop, p.price, made=made))
            elif problem is None:
                team_kept[what].append(
                    PaddyKeeper(p.home, p.away, when, p.side, p.team or "", p.n, p.price, made=made))
        elif problem is None:
            most_kept.append(PaddyMost(p.home, p.away, when, p.market,
                                       p.home_price, p.tie_price, p.away_price))
        if problem:
            rejected.append({"match": f"{p.home} v {p.away}", "reason": problem})
    store_most(most_kept)
    store_paddy(team_kept["saves"])
    fouls.store_paddy(team_kept["fouls"])
    sot.store_paddy(team_kept["sot"])
    wop.store_paddy(team_kept["wop"])
    return {"stored": len(most_kept) + sum(len(v) for v in team_kept.values()), "rejected": rejected}
