"""Goalkeeper saves: Paddy Power's price for one goalkeeper's "N or more
saves" against Bookie Bashing's FAIR for the same keeper and N. Both halves
come from the Scraper on the Hub; OddsPapi has no part in it (it carries no
saves market at all). Callum, 11 Nov 2026: "The saves prices come from paddy
and bookiebashing, oddspapi has nothing to deal with it".

THE FAIR. Pinnacle does not post a saves ladder, so there is nothing to de-vig
here; Bookie Bashing publishes fair saves prices, but behind a login, so they
are read by the Scraper service in a logged-in browser (scraper/, the
`bb_saves` parser) and posted, through the Hub, to /api/paddy/saves-fair.
Nothing on the server ever holds the Bookie Bashing login. PER GOALKEEPER
(1 Dec 2026): Paddy sells "Goalkeeper To Make N Or More Saves" and no
match-total saves market, so each fair is one keeper's "N or more", stored
under the game, the keeper's side ("home" | "away") and the line N - 0.5. A row
with no side is the old match total: the ingest refuses it.

PADDY'S PRICE. Read off Paddy's match page by the Paddy sweep's parser and
posted in the same batches as the "most" rows, to /api/paddy/most-prices
(market `keeper_saves`: side, team, n, price). Kept in PADDY_STORE with the
most rows' freshness and size (cards/most.py: 36 h, 5,000 entries).

THE JOIN (`saves_value`). Each Paddy price is joined to a sweep fixture as
most.py joins its Scraper rows (`team_similarity` at MIN_TEAM_SIMILARITY on
both names, within KICKOFF_TOLERANCE_HOURS); the fair is `fair_for_keeper` on
that fixture's names, the same side, at line n - 0.5. Over only: Paddy sells
"N or more" alone, there is no Under to bet. Edge = Paddy / fair - 1, a row
when it clears the minimum edge, Paddy's board only. The row's market key is
`keeper_saves_<side>` (the feed's `market` is "saves") and the feed's pick
reads "Brentford keeper 4+ saves", the team as the fixture names it
(cards/feed.py::describe). A fair with no Paddy price makes no entry.

The fair price is taken as given — it is already de-vigged — so a row's
"pinnacle_odds" and "fair_odds" are both the Bookie Bashing figure and its
margin is 0. Where only one side is sent, the other is its complement.
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from ..normalise import team_similarity
from ..ttl_cache import TTLCache
from .value import CardValueRow, _market_label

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


@dataclass
class PaddyKeeper:
    """Paddy Power's price for one goalkeeper to make `n` or more saves."""
    home: str
    away: str
    kickoff: datetime
    side: str        # the keeper's: "home" | "away"
    team: str        # the keeper's team as Paddy names it ("" if not sent)
    n: int           # "n or more saves"
    price: float     # Paddy's decimal odds


# The most rows' freshness and size (cards/most.py STORE): a Paddy price older
# than a most row may be is not used. Not imported: most.py imports this module.
PADDY_TTL = 36 * 3600
PADDY_MAXSIZE = 5000
PADDY_STORE = TTLCache(ttl=PADDY_TTL, maxsize=PADDY_MAXSIZE)

# What the last `saves_value` did, for /paddy/diagnostics (cards/feed.py::diagnose).
LAST_RUN: dict = {}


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


def store_paddy(entries: list[PaddyKeeper]) -> None:
    for e in entries:
        PADDY_STORE.set((e.home.lower(), e.away.lower(), e.kickoff.date(), e.side, e.n), e)


def _parse_time(raw: str) -> datetime | None:
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _best_match(home: str, away: str, start: datetime | None, entries, key) -> dict:
    """Per `key(entry)`, the entry whose teams best match `home` and `away`
    (both at MIN_TEAM_SIMILARITY or better) within KICKOFF_TOLERANCE_HOURS of
    `start`."""
    best: dict = {}
    for e in entries:
        if start and abs((e.kickoff - start).total_seconds()) > KICKOFF_TOLERANCE_HOURS * 3600:
            continue
        score = min(team_similarity(e.home, home), team_similarity(e.away, away))
        if score < MIN_TEAM_SIMILARITY:
            continue
        k = key(e)
        if k not in best or score > best[k][0]:
            best[k] = (score, e)
    return {k: e for k, (_, e) in best.items()}


def fair_for_keeper(home: str, away: str, kickoff: datetime | str, side: str,
                    entries=None) -> dict[float, FairSaves]:
    """One goalkeeper's fair lines, by line (N - 0.5): the game matched by
    both names (MIN_TEAM_SIMILARITY) and the kick-off within
    KICKOFF_TOLERANCE_HOURS, the keeper by his side."""
    entries = STORE.values() if entries is None else entries
    start = _parse_time(kickoff) if isinstance(kickoff, str) else kickoff
    if start is not None and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return _best_match(home, away, start, [e for e in entries if e.side == side],
                       key=lambda e: e.line)


def _paddy_for(event: dict, entries) -> dict[tuple[str, int], PaddyKeeper]:
    """Paddy's keeper prices for one fixture, by (side, n): best team match,
    on the right day — most.py::_paddy_for's rule."""
    return _best_match(event.get("home_team", ""), event.get("away_team", ""),
                       _parse_time(event.get("commence_time", "")), entries,
                       key=lambda e: (e.side, e.n))


def saves_value(events: list[dict], min_edge: float, prices=None,
                fairs=None) -> list[CardValueRow]:
    """Value rows for Paddy's "keeper to make N or more saves" prices that have
    Bookie Bashing's fair for that keeper at line N - 0.5. Over only. Paddy
    Power's board only: the caller (feed.price_events) sees to that."""
    prices = PADDY_STORE.values() if prices is None else prices
    fairs = STORE.values() if fairs is None else fairs
    rows: list[CardValueRow] = []
    matched: set[int] = set()
    paired = 0
    for event in events if prices else []:
        home, away = event.get("home_team", ""), event.get("away_team", "")
        by_side: dict[str, dict[float, FairSaves]] = {}
        for (side, n), quote in _paddy_for(event, prices).items():
            matched.add(id(quote))
            if side not in by_side:
                by_side[side] = fair_for_keeper(home, away, event.get("commence_time", ""),
                                                side, fairs)
            line = n - 0.5
            fair = by_side[side].get(line)
            if fair is None:
                continue
            paired += 1
            edge = round(quote.price / fair.over - 1, 4)
            if edge < min_edge:
                continue
            market_key = f"keeper_saves_{side}"
            rows.append(CardValueRow(
                event_id=event["id"],
                home_team=home,
                away_team=away,
                commence_time=event.get("commence_time", ""),
                sport_key=event.get("sport_key", ""),
                market_key=market_key,
                market_label=_market_label(market_key, "Over", line),
                line=line,
                side="Over",
                paddy_odds=round(quote.price, 3),
                pinnacle_odds=round(fair.over, 3),
                fair_odds=round(fair.over, 3),
                pinnacle_margin=0.0,
                edge=edge,
                basis="saves",
            ))
    unmatched = sorted({f"{p.home} v {p.away}" for p in prices if id(p) not in matched})
    LAST_RUN.clear()
    LAST_RUN.update(paddy_prices=len(prices), fairs=len(fairs), matched=len(matched),
                    paired=paired, rows=len(rows), min_edge=min_edge,
                    unmatched=unmatched[:5])
    rows.sort(key=lambda r: r.edge, reverse=True)
    return rows
