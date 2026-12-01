"""Goalkeeper saves: a FAIR price per goalkeeper read off Bookie Bashing by the
Scraper on the Hub, against Paddy Power's own price.

WHY TWO PLACES. Pinnacle does not post a saves ladder, so there is nothing to
de-vig here, and OddsPapi carries no saves market at all; Bookie Bashing
publishes fair saves prices, but behind a login, so they are read by the
Scraper service in a logged-in browser (scraper/, the `bb_saves` parser) and
posted, through the Hub, to /api/paddy/saves-fair. Nothing on the server ever
holds the Bookie Bashing login.

SCOPE. PER GOALKEEPER (1 Dec 2026): Paddy sells "Goalkeeper To Make N Or More
Saves" (N = 1..12) and no match-total saves market, so each fair is one
keeper's "N or more", stored under the game, the keeper's side ("home" |
"away") and the line N - 0.5. A row with no side is the old match total: the
ingest refuses it. Paddy's own saves prices come from Paddy's page through the
Scraper, never OddsPapi; until they arrive `saves_value` still looks for an
OddsPapi market (it finds none) and is to be rewritten then, over
`fair_for_keeper`.

The fair price is taken as given — it is already de-vigged — so a row's
"pinnacle_odds" and "fair_odds" are both the Bookie Bashing figure and its
margin is 0. Where only one side is sent, the other is its complement.
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from ..normalise import team_similarity
from ..ttl_cache import TTLCache
from ..pricing.counts.lines import is_half_line
from .oddspapi import SAVES
from .value import CardValueRow, _get_bookmaker, _get_market, _market_label, _price

# A fair price outlives the game it is for by long enough to settle the
# feed, never longer. 36h covers a price read the day before kickoff.
FAIR_TTL = 36 * 3600
# Hundreds of games a weekend at a handful of lines each; a hard ceiling
# stops a runaway local script filling memory (ttl_cache.py).
FAIR_MAXSIZE = 5000
# Same bar the coupon tracker uses to accept a fuzzy team match.
MIN_TEAM_SIMILARITY = 0.80
# A fair price is for the game on that DAY: never join one to a fixture
# more than this far from the kickoff it was sent with.
KICKOFF_TOLERANCE_HOURS = 12


@dataclass
class FairSaves:
    home: str
    away: str
    kickoff: datetime
    side: str        # the keeper's: "home" | "away"
    line: float      # N - 0.5 for "N or more saves"
    over: float      # fair decimal odds
    under: float
    team: str = ""   # the keeper's team as Bookie Bashing's builder names it


STORE = TTLCache(ttl=FAIR_TTL, maxsize=FAIR_MAXSIZE)


def complete(over: float | None, under: float | None) -> tuple[float, float] | None:
    """Both fair prices, the missing one as the complement. None if neither,
    or if the two given are not a fair pair (more than 2% off summing to 1)."""
    if over and under:
        if abs(1 / over + 1 / under - 1) > 0.02:
            return None
        return over, under
    one = over or under
    if not one or one <= 1:
        return None
    other = 1 / (1 - 1 / one)
    return (one, other) if over else (other, one)


def store(entries: list[FairSaves]) -> None:
    for e in entries:
        STORE.set((e.home.lower(), e.away.lower(), e.kickoff.date(), e.side, e.line), e)


def _parse_time(raw: str) -> datetime | None:
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _best_by_line(home: str, away: str, start: datetime | None,
                  entries) -> dict[float, FairSaves]:
    """Per line, the entry whose teams best match `home` and `away` (both at
    MIN_TEAM_SIMILARITY or better) within KICKOFF_TOLERANCE_HOURS of `start`."""
    best: dict[float, tuple[float, FairSaves]] = {}
    for e in entries:
        if start and abs((e.kickoff - start).total_seconds()) > KICKOFF_TOLERANCE_HOURS * 3600:
            continue
        score = min(team_similarity(e.home, home), team_similarity(e.away, away))
        if score < MIN_TEAM_SIMILARITY:
            continue
        if e.line not in best or score > best[e.line][0]:
            best[e.line] = (score, e)
    return {line: e for line, (_, e) in best.items()}


def _fair_for(event: dict, entries: list[FairSaves]) -> dict[float, FairSaves]:
    """The fair lines for one fixture: best team match, on the right day."""
    return _best_by_line(event.get("home_team", ""), event.get("away_team", ""),
                         _parse_time(event.get("commence_time", "")), entries)


def fair_for_keeper(home: str, away: str, kickoff: datetime | str, side: str,
                    entries=None) -> dict[float, FairSaves]:
    """One goalkeeper's fair lines, by line (N - 0.5): the game matched as
    `_fair_for` matches a fixture (both names, the kick-off within
    KICKOFF_TOLERANCE_HOURS), the keeper by his side. For pricing Paddy's
    "Goalkeeper To Make N Or More Saves" once the Scraper reads them."""
    entries = STORE.values() if entries is None else entries
    start = _parse_time(kickoff) if isinstance(kickoff, str) else kickoff
    if start is not None and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return _best_by_line(home, away, start, [e for e in entries if e.side == side])


def saves_value(events: list[dict], min_edge: float, entries=None,
                book: str = "paddypower") -> list[CardValueRow]:
    """Value rows for every saves line `book` prices that has a fair price.
    The fair is Bookie Bashing's, whoever the bookmaker is."""
    entries = STORE.values() if entries is None else entries
    if not entries:
        return []
    rows = []
    for event in events:
        paddy = _get_bookmaker(event, book)
        if paddy is None:
            continue
        outcomes = _get_market(paddy, SAVES)
        if not outcomes:
            continue
        for line, fair in _fair_for(event, entries).items():
            if not is_half_line(line):      # pushes are never bet
                continue
            for side, fair_odds in (("Over", fair.over), ("Under", fair.under)):
                paddy_price = _price(outcomes, side, line)
                if paddy_price is None:
                    continue
                edge = round(paddy_price / fair_odds - 1, 4)
                if edge < min_edge:
                    continue
                rows.append(CardValueRow(
                    event_id=event["id"],
                    home_team=event.get("home_team", ""),
                    away_team=event.get("away_team", ""),
                    commence_time=event.get("commence_time", ""),
                    sport_key=event.get("sport_key", ""),
                    market_key=SAVES,
                    market_label=_market_label("saves", side, line),
                    line=line,
                    side=side,
                    paddy_odds=round(paddy_price, 3),
                    pinnacle_odds=round(fair_odds, 3),
                    fair_odds=round(fair_odds, 3),
                    pinnacle_margin=0.0,
                    edge=edge,
                    basis="saves",
                ))
    rows.sort(key=lambda r: r.edge, reverse=True)
    return rows
