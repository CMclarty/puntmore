"""Goalkeeper saves: Paddy Power's price for one goalkeeper's "N or more
saves" against Bookie Bashing's FAIR for the same keeper and N. Both halves
come from the Scraper on the Hub; OddsPapi has no part in it (it carries no
saves market at all). Callum, 11 Nov 2026: "The saves prices come from paddy
and bookiebashing, oddspapi has nothing to deal with it".

THE FAIR. Pinnacle does not post a saves ladder, so there is nothing to de-vig
here; Bookie Bashing publishes fair saves prices, but behind a login, so they
are read by the Scraper service in a logged-in browser (scraper/, the
`bb_saves_coupon` parser off the Betbuilder Coupon, or `bb_saves` off the bet
builder) and posted, through the Hub, to /api/paddy/saves-fair.
Nothing on the server ever holds the Bookie Bashing login. PER GOALKEEPER
(1 Dec 2026): Paddy sells "Goalkeeper To Make N Or More Saves" and no
match-total saves market, so each fair is one keeper's "N or more", stored
under the game, the keeper's side ("home" | "away") and the line N - 0.5. A row
with no side is the old match total: the ingest refuses it.

PADDY'S PRICE. Read off Paddy's match page by the Paddy sweep's parser and
posted in the same batches as the "most" rows, to /api/paddy/most-prices
(market `keeper_saves`: side, team, n, price), and resent every minute.

FRESHNESS. Every stored entry carries `received`, stamped on every post that
carries it. Nothing is priced off a Paddy price older than PADDY_MAX_AGE_S
(15 min; the Scraper itself refuses older) or a fair older than
FAIR_MAX_AGE_S (2 h; the fair reader takes many minutes to get round every
game in its 72-hour window), so a price that stops being sent leaves the
board. A fair row may say when the fair was made (`made`, the post's
`fresh_at`: `bb_saves_coupon` re-sends the same table every minute between
its hourly refreshes); then `received` is that time, never later than the
post, so a fair is priced at most FAIR_MAX_AGE_S after the refresh that made
it however often it is re-sent. A row without it is aged from its post, as
before (`bb_saves`, an older Scraper). A Paddy price row says when the
Scraper read it (`fresh_at`, 14 Dec 2026): the time of the newest payload of
Paddy's page that carried it. Then `received` is that time, never later than
the post, and a price read earlier than the one held for the same line never
replaces it while that one is fresh (`newer_reads`; one already past
PADDY_MAX_AGE_S by Render's clock gives way, so a step back of the Scraper's
clock cannot lock a line), so a price resent each minute is as old as its
read, not as its post: a team's shots on target are read only when the sweep clicks Shots
(cards/sot.py), and were shown as new for up to 15 minutes after their read
went stale. A row without it is aged from its post (an older Scraper). The
stores' own TTLs only bound memory.

THE JOIN (`saves_value`). Each Paddy price is joined to a sweep fixture as
most.py joins its Scraper rows (`team_similarity` at MIN_TEAM_SIMILARITY on
both names, within KICKOFF_TOLERANCE_HOURS); the fair is `fair_for_keeper` on
that fixture's names, the same side, at line n - 0.5. Paddy's, Bookie
Bashing's and OddsPapi's names are never compared for equality. An entry that
scores as well or better the other way round (its home against the fixture's
away) is never joined: "Manchester City" and "Manchester United" score 0.81,
so a derby posted the wrong way round would otherwise join straight. An
unreadable kick-off joins nothing. Where two entries score the same for one
keeper and N (a kick-off moved across midnight is stored under both days),
the newest received wins. Over only: Paddy sells
"N or more" alone, there is no Under to bet. Edge = Paddy / fair - 1, a row
when it clears the minimum edge, Paddy's board only. An edge above
MAX_PLAUSIBLE_EDGE (+100%) is taken for a misread: never a row, counted as
`implausible`. A row is shown only for a Paddy price from MIN_PADDY_ODDS (1.1)
to MAX_PADDY_ODDS (10), inclusive (Callum, 1 Dec 2026); one outside is stored
but never a row, counted as `outside_odds_limits`. The row's market key is
`keeper_saves_<side>` (the feed's `market` is "saves") and the feed's pick
reads "Brentford keeper 4+ saves", the team as the fixture names it
(cards/feed.py::describe). A fair with no Paddy price makes no entry.

The fair price is taken as given — it is already de-vigged — so a row's
"pinnacle_odds" and "fair_odds" are both the Bookie Bashing figure and its
margin is 0. Where only one side is sent, the other is its complement.

ONE PROCESS, TWO MARKETS (2 Dec 2026). Team fouls (cards/fouls.py; Callum:
"in addition to the saves bets, same process but for team fouls") are the
same process: Paddy's "Team To Commit N Or More Fouls" per team against Bookie
Bashing's fair for that team and N. Everything here is written over a
`PerTeamMarket` (its names and its own two stores and last pass), `MARKET`
being the saves'; every saves name below keeps its meaning and its default,
so the saves are unchanged. Each market keeps its own stores: a keeper's
fair never prices a team's fouls, or the other way round. Team shots on target
(cards/sot.py, 10 Dec 2026; Callum, 2 Dec 2026: "Add team shots and team shots
on targets to the paddy tracker as before") are the third such market.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..config import settings
from ..normalise import team_similarity
from ..ttl_cache import MISS, TTLCache
from .value import CardValueRow, _market_label

# The stores' TTLs bound memory only: what is PRICED is decided by the
# freshness limits below. 36h outlives any game a price was read for.
FAIR_TTL = 36 * 3600
PADDY_TTL = 36 * 3600
# Priced only while this fresh (seconds since the Scraper read a Paddy price,
# or since the post that last carried a row that does not say). The Scraper
# resends Paddy's prices every minute and refuses its own older than 15 minutes; Bookie Bashing's reader takes many minutes to get round
# every game in its 72-hour window.
PADDY_MAX_AGE_S = 15 * 60
FAIR_MAX_AGE_S = 2 * 3600
# 72 hours of games, each two keepers at about eight lines (16 a game), with
# headroom; a hard ceiling stops a runaway script filling memory
# (ttl_cache.py). Evictions are counted in /paddy/diagnostics.
FAIR_MAXSIZE = 20000
PADDY_MAXSIZE = 20000
# Same bar the coupon tracker uses to accept a fuzzy team match.
MIN_TEAM_SIMILARITY = 0.80
# A fair price is for the game on that DAY: never join one to a fixture
# more than this far from the kickoff it was sent with.
KICKOFF_TOLERANCE_HOURS = 12
# A keeper's price twice its fair is a misread, not a bet.
MAX_PLAUSIBLE_EDGE = 1.0
# A saves row is shown only for a Paddy price in this range, inclusive
# (Callum, 1 Dec 2026: "set a limit of 10 odds as the upper limit and 1.1 as
# the lowest"). A price outside it is still stored, never shown or alerted.
MIN_PADDY_ODDS = 1.1
MAX_PADDY_ODDS = 10.0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class FairLine:
    """Bookie Bashing's fair for one team's "N or more" (saves: its keeper's;
    fouls, shots on target: the team's)."""
    home: str
    away: str
    kickoff: datetime
    side: str        # the team's (the keeper's): "home" | "away"
    line: float      # N - 0.5 for "N or more"
    over: float      # fair decimal odds
    under: float
    team: str = ""   # the team as Bookie Bashing names it
    received: datetime = field(default_factory=_utcnow)   # the last post carrying it, or `made`
    made: datetime | None = None     # when the fair was made, as the post says (FRESHNESS)


FairSaves = FairLine


@dataclass
class PaddyLine:
    """Paddy Power's price for one team's "n or more" (saves: one goalkeeper
    to make n or more saves; fouls: one team to commit n or more fouls; SOT:
    one team to have n or more shots on target)."""
    home: str
    away: str
    kickoff: datetime
    side: str        # the team's (the keeper's): "home" | "away"
    team: str        # the team as Paddy names it ("" if not sent)
    n: int           # "n or more"
    price: float     # Paddy's decimal odds
    received: datetime = field(default_factory=_utcnow)   # the last post carrying it, or `made`
    made: datetime | None = None     # when the Scraper read the price, as the post says (FRESHNESS)


PaddyKeeper = PaddyLine


@dataclass(frozen=True, eq=False)
class PerTeamMarket:
    """One of Paddy's per-team "N or more" markets priced against Bookie
    Bashing's fair for the same team and N: its names and its own stores."""
    name: str            # the feed's `market`, the rows' `basis`, the diagnostics' key
    paddy_market: str    # the Paddy row's `market` on /most-prices; value rows' key is `<it>_<side>`
    fairs: TTLCache      # Bookie Bashing's fairs
    prices: TTLCache     # Paddy's prices
    last_run: dict       # the Paddy sweep's last pass, for /paddy/diagnostics


STORE = TTLCache(ttl=FAIR_TTL, maxsize=FAIR_MAXSIZE)
PADDY_STORE = TTLCache(ttl=PADDY_TTL, maxsize=PADDY_MAXSIZE)

# What the Paddy sweep's last pass did, for /paddy/diagnostics (`status`).
# Written by the sweep alone (saves_value(record=True)), never a page.
LAST_RUN: dict = {}

# The saves: the default of every function below.
MARKET = PerTeamMarket("saves", "keeper_saves", STORE, PADDY_STORE, LAST_RUN)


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


def store(entries: list[FairLine], now: datetime | None = None, *,
          market: PerTeamMarket | None = None) -> None:
    """Stamp each entry `received`: the post's time, or when the fair was made
    when the row says so (never later than the post), and keep it in the
    market's fairs (the saves' unless told)."""
    now = now or _utcnow()
    for e in entries:
        e.received = now if e.made is None else min(now, e.made)
    (market or MARKET).fairs.set_many(
        ((e.home.lower(), e.away.lower(), e.kickoff.date(), e.side, e.line), e) for e in entries)


def store_paddy(entries: list[PaddyLine], now: datetime | None = None, *,
                market: PerTeamMarket | None = None) -> None:
    """Stamp each price `received`: when the Scraper read it, when the row
    says so (never later than the post), else the post's time; and keep it
    in the market's prices (the saves' unless told)."""
    now = now or _utcnow()
    for e in entries:
        e.received = now if e.made is None else min(now, e.made)
    (market or MARKET).prices.set_many(newer_reads(
        (market or MARKET).prices,
        (((e.home.lower(), e.away.lower(), e.kickoff.date(), e.side, e.n), e) for e in entries), now))


def newer_reads(store: TTLCache, items, now: datetime) -> list[tuple]:
    """The (key, entry) pairs to store: for each key the entry read last
    (`received`), never one older than a held entry that is still fresh (a
    drop file sent late must not take a fresher price's place; 14 Dec 2026).
    A held entry already past PADDY_MAX_AGE_S by Render's clock holds
    nothing: after a step back of the Scraper's clock every new read looks
    older than it, and would otherwise be refused until it expired."""
    best: dict = {}
    for k, e in items:
        if k not in best or e.received >= best[k].received:
            best[k] = e
    out = []
    for k, e in best.items():
        held = store.peek(k)
        if (held is not MISS and held.received > e.received
                and _age_s(held, now) <= PADDY_MAX_AGE_S):
            continue
        out.append((k, e))
    return out


def _parse_time(raw: str) -> datetime | None:
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _best_match(home: str, away: str, start: datetime | None, entries, key) -> dict:
    """Per `key(entry)`, the entry whose teams best match `home` and `away`
    (both at MIN_TEAM_SIMILARITY or better) within KICKOFF_TOLERANCE_HOURS of
    `start`. Nothing without a kick-off. An entry that scores as well or
    better the other way round cannot be told from its reverse and is never
    joined. Equal scores: the newest received wins."""
    if start is None:
        return {}
    best: dict = {}
    for e in entries:
        if abs((e.kickoff - start).total_seconds()) > KICKOFF_TOLERANCE_HOURS * 3600:
            continue
        score = min(team_similarity(e.home, home), team_similarity(e.away, away))
        if score < MIN_TEAM_SIMILARITY:
            continue
        if min(team_similarity(e.home, away), team_similarity(e.away, home)) >= score:
            continue
        k = key(e)
        if (k not in best or score > best[k][0]
                or (score == best[k][0] and e.received > best[k][1].received)):
            best[k] = (score, e)
    return {k: e for k, (_, e) in best.items()}


def fair_for_keeper(home: str, away: str, kickoff: datetime | str, side: str,
                    entries=None, *, market: PerTeamMarket | None = None) -> dict[float, FairLine]:
    """One goalkeeper's (one team's) fair lines, by line (N - 0.5): the game
    matched by `_best_match` (both names, the kick-off within
    KICKOFF_TOLERANCE_HOURS; an unreadable kick-off matches nothing), the
    keeper by his side. Every entry given (else the market's store), fresh or
    not: `saves_value` filters by age first."""
    entries = (market or MARKET).fairs.values() if entries is None else entries
    start = _parse_time(kickoff) if isinstance(kickoff, str) else kickoff
    if start is not None and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return _best_match(home, away, start, [e for e in entries if e.side == side],
                       key=lambda e: e.line)


def _paddy_for(event: dict, entries) -> dict[tuple[str, int], PaddyLine]:
    """Paddy's keeper prices for one fixture, by (side, n): best team match,
    on the right day — most.py::_paddy_for's rule, with `_best_match`'s
    reverse and tie rules."""
    return _best_match(event.get("home_team", ""), event.get("away_team", ""),
                       _parse_time(event.get("commence_time", "")), entries,
                       key=lambda e: (e.side, e.n))


def _age_s(e, now: datetime) -> float:
    return (now - e.received).total_seconds()


def saves_value(events: list[dict], min_edge: float, prices=None, fairs=None, *,
                now: datetime | None = None, record: bool = False,
                market: PerTeamMarket | None = None) -> list[CardValueRow]:
    """Value rows for Paddy's "keeper to make N or more saves" prices (or the
    market's: "team to commit N or more fouls", "team to have N or more shots
    on target") that have Bookie Bashing's
    fair for that keeper (team) at line N - 0.5. Over only, fresh
    prices only (PADDY_MAX_AGE_S, FAIR_MAX_AGE_S), Paddy's price from
    MIN_PADDY_ODDS to MAX_PADDY_ODDS, never an edge above
    MAX_PLAUSIBLE_EDGE. Paddy Power's board only: the caller
    (feed.price_events) sees to that. `record`: the sweep's pass, which
    alone writes the market's last pass (LAST_RUN for the saves)."""
    market = market or MARKET
    now = now or _utcnow()
    prices = market.prices.values() if prices is None else prices
    fairs = market.fairs.values() if fairs is None else fairs
    fresh_prices = [p for p in prices if _age_s(p, now) <= PADDY_MAX_AGE_S]
    fresh_fairs = [f for f in fairs if _age_s(f, now) <= FAIR_MAX_AGE_S]
    rows: list[CardValueRow] = []
    matched: set[int] = set()
    paired = implausible = outside = 0
    for event in events if fresh_prices else []:
        home, away = event.get("home_team", ""), event.get("away_team", "")
        by_side: dict[str, dict[float, FairLine]] = {}
        for (side, n), quote in _paddy_for(event, fresh_prices).items():
            matched.add(id(quote))
            if side not in by_side:
                by_side[side] = fair_for_keeper(home, away, event.get("commence_time", ""),
                                                side, fresh_fairs)
            line = n - 0.5
            fair = by_side[side].get(line)
            if fair is None:
                continue
            paired += 1
            if not MIN_PADDY_ODDS <= quote.price <= MAX_PADDY_ODDS:
                outside += 1
                continue
            edge = round(quote.price / fair.over - 1, 4)
            if edge > MAX_PLAUSIBLE_EDGE:
                implausible += 1
                continue
            if edge < min_edge:
                continue
            market_key = f"{market.paddy_market}_{side}"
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
                basis=market.name,
            ))
    if record:
        unmatched = sorted({f"{p.home} v {p.away}" for p in fresh_prices
                            if id(p) not in matched})
        market.last_run.clear()
        market.last_run.update(
            at=now.isoformat(), paddy_prices=len(prices), fairs=len(fairs),
            stale_paddy=len(prices) - len(fresh_prices), stale_fairs=len(fairs) - len(fresh_fairs),
            matched=len(matched), paired=paired, outside_odds_limits=outside,
            implausible=implausible, rows=len(rows),
            value_rows=sum(r.edge >= settings.cards_min_edge for r in rows),
            min_edge=min_edge, unmatched=unmatched[:5])
    rows.sort(key=lambda r: r.edge, reverse=True)
    return rows


def _ages(entries, now: datetime) -> dict | None:
    ages = [_age_s(e, now) for e in entries]
    return {"oldest": round(max(ages)), "newest": round(min(ages))} if ages else None


def status(now: datetime | None = None, *, market: PerTeamMarket | None = None) -> dict:
    """/paddy/diagnostics' `saves` (`fouls`, `sot` for those markets): what is held now (sizes, the ages of the
    oldest and newest entry, evictions by the size ceiling) and the sweep's
    last pass (LAST_RUN): stale entries skipped, Paddy prices `matched` to a
    sweep fixture, `paired` with a fair for that keeper at that line,
    `outside_odds_limits` (Paddy's price below MIN_PADDY_ODDS or above
    MAX_PADDY_ODDS), `implausible` (an edge above +100%), `rows` priced at the sweep's floor
    and `value_rows` at the board's minimum edge, and up to five fresh
    `unmatched` games (a team name the alias table does not fold, a derby
    posted the wrong way round, or no such fixture)."""
    market = market or MARKET
    now = now or _utcnow()
    paddy, fairs = market.prices.values(), market.fairs.values()
    run = dict(market.last_run)
    return {
        "paddy_prices_held": len(paddy), "fairs_held": len(fairs),
        "paddy_age_s": _ages(paddy, now), "fairs_age_s": _ages(fairs, now),
        "paddy_max_age_s": PADDY_MAX_AGE_S, "fair_max_age_s": FAIR_MAX_AGE_S,
        "evicted": {"paddy": market.prices.evicted, "fairs": market.fairs.evicted},
        "last_pass_at": run.get("at"),
        "stale_paddy": run.get("stale_paddy", 0), "stale_fairs": run.get("stale_fairs", 0),
        "matched": run.get("matched", 0), "paired": run.get("paired", 0),
        "outside_odds_limits": run.get("outside_odds_limits", 0),
        "implausible": run.get("implausible", 0), "rows": run.get("rows", 0),
        "value_rows": run.get("value_rows", 0), "min_edge": run.get("min_edge"),
        "unmatched": run.get("unmatched", []),
    }
