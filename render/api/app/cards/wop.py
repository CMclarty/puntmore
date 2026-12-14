"""WOPs ("What Odds Paddy", Paddy Power's prebuilt bet builders): Paddy's price
for three of them per team, held for pairing with a fair. The register, 12 Dec
2026, Callum: WOPs go through the same path as the saves, team fouls and team
shots on target ("I like that approach"; "I want it to be sort of one sort of
hub or portal for the scraper").

PADDY'S PRICE. Read off Paddy's match page by the Paddy sweep's parser
(scraper/parsers/pp_most.py) from the "#WhatOddsPaddy - ..." markets, one row
per team and WOP, posted in the same batches as the saves to
/api/paddy/most-prices (market `wop`: side, team, wop, price). The three WOPs,
`side` and `team` the team scoring and winning the corners:

    1g5c    <Team> 1+ goals & <Team> 5+ corners
    2g6c    <Team> 2+ goals & <Team> 6+ corners
    1g5c2k  <Team> 1+ goals, <Team> 5+ corners & the other team 2+ cards

Held in memory like the per-team markets' prices (cards/saves.py): the newest
read for each (home, away, kick-off day, side, wop) wins, stamped `received`
(when the Scraper read it, the row's `fresh_at`, as the saves' prices are;
else the post; an older read never replaces a newer one still fresh,
`saves.newer_reads`), and a price older than PADDY_MAX_AGE_S (the saves',
15 min; the Scraper resends every minute) is stale. The store's TTL only bounds memory.

NOT YET (slice 2): the fair, from a Bookie Bashing Betbuilder Coupon posted to
a `/api/paddy/wop-fair` route into FAIR_STORE under the same key (`key`), the
pairing on (event, side, wop), feed rows and the Paddy page. Until then
/paddy/diagnostics' `wop` says what is held, with no fairs and no rows.
"""
from dataclasses import dataclass, field
from datetime import date, datetime

from ..ttl_cache import TTLCache
from . import saves

WOPS = ("1g5c", "2g6c", "1g5c2k")
PADDY_MAX_AGE_S = saves.PADDY_MAX_AGE_S
# 72 hours of games, two teams at three WOPs each, with headroom (ttl_cache.py:
# every cache bounded; evictions counted in /paddy/diagnostics).
PADDY_MAXSIZE = 5000
FAIR_MAXSIZE = 5000


@dataclass
class PaddyWop:
    """Paddy Power's price for one team's WOP."""
    home: str
    away: str
    kickoff: datetime
    side: str        # the team's: "home" | "away"
    team: str        # the team as Paddy names it ("" if not sent)
    wop: str         # one of WOPS
    price: float     # Paddy's decimal odds
    received: datetime = field(default_factory=saves._utcnow)   # the last post carrying it, or `made`
    made: datetime | None = None     # when the Scraper read the price (cards/saves.py, FRESHNESS)


PADDY_STORE = TTLCache(ttl=saves.PADDY_TTL, maxsize=PADDY_MAXSIZE)
# The fairs, keyed as PADDY_STORE: empty until slice 2's ingest.
FAIR_STORE = TTLCache(ttl=saves.FAIR_TTL, maxsize=FAIR_MAXSIZE)
# The pairing's last pass, for /paddy/diagnostics: empty until slice 2.
LAST_RUN: dict = {}


def key(e) -> tuple[str, str, date, str, str]:
    """The event (both names, the kick-off's day), the side and the WOP: one
    entry per team's WOP, the key a fair will be paired on."""
    return e.home.lower(), e.away.lower(), e.kickoff.date(), e.side, e.wop


def store_paddy(entries: list[PaddyWop], now: datetime | None = None) -> None:
    now = now or saves._utcnow()
    for e in entries:
        e.received = now if e.made is None else min(now, e.made)
    PADDY_STORE.set_many(saves.newer_reads(PADDY_STORE, ((key(e), e) for e in entries), now))


def status(now: datetime | None = None) -> dict:
    """/paddy/diagnostics' `wop`: Paddy's prices held (their count and the ages
    of the oldest and newest), how many of them are past PADDY_MAX_AGE_S
    (`stale_paddy`), evictions by the size ceiling, and the fairs and rows,
    none until slice 2 brings the fair."""
    now = now or saves._utcnow()
    paddy, fairs = PADDY_STORE.values(), FAIR_STORE.values()
    run = dict(LAST_RUN)
    return {
        "wops": list(WOPS),
        "paddy_prices_held": len(paddy), "fairs_held": len(fairs),
        "paddy_age_s": saves._ages(paddy, now), "fairs_age_s": saves._ages(fairs, now),
        "paddy_max_age_s": PADDY_MAX_AGE_S,
        "stale_paddy": sum(saves._age_s(e, now) > PADDY_MAX_AGE_S for e in paddy),
        "evicted": {"paddy": PADDY_STORE.evicted, "fairs": FAIR_STORE.evicted},
        "rows": run.get("rows", 0), "value_rows": run.get("value_rows", 0),
    }
