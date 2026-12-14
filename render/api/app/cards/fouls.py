"""Team fouls: Paddy Power's price for one team to commit N or more fouls
against Bookie Bashing's FAIR for the same team and N. Callum, 2 Dec 2026: "in
addition to the saves bets, same process but for team fouls".

The same process as the goalkeeper saves in every respect, and the same code:
cards/saves.py, over this module's `MARKET` (its names and its own two
stores and last pass, so a keeper's fair never prices a team's fouls). What
that module says about freshness (PADDY_MAX_AGE_S, FAIR_MAX_AGE_S, a fair aged
from its `fresh_at`), the join to the sweep's fixtures, the odds limits
(MIN_PADDY_ODDS, MAX_PADDY_ODDS), the minimum edge and the misread rule
(MAX_PLAUSIBLE_EDGE) holds here as written. The limits are the saves' by the
builder's call (2 Dec 2026), not a decision of Callum's for fouls.

PADDY'S PRICE. Read off Paddy's match page by the Paddy sweep's parser
(scraper/parsers/pp_most.py), from the same arrival event-page as the saves:
"Team To Commit N Or More Fouls" (TEAM_TO_COMMIT_<N>_OR_MORE_FOULS, N = 8..16
seen on 2 Dec 2026), one row per team and N, posted in the same batches to
/api/paddy/most-prices (market `team_fouls`: side, team, n, price).

THE FAIR. Bookie Bashing's for that team and N, posted to
/api/paddy/fouls-fair, one row per team's "N or more" with `line` = N - 0.5
exactly as the saves fairs (routers/saves_ingest.py), or with `market` "fouls"
to /api/paddy/team-fair: since 14 Dec 2026 the Scraper's `bb_team_stats`
reads them off Bookie Bashing's bet builder and posts there.

A row's market key is `team_fouls_<side>` (the feed's `market` is "fouls",
its `basis` "fouls") and its pick "Liverpool 10+ fouls", the team as the
fixture names it (cards/feed.py::describe). A fair with no Paddy price makes
no entry.
"""
from datetime import datetime

from ..ttl_cache import TTLCache
from . import saves
from .value import CardValueRow

STORE = TTLCache(ttl=saves.FAIR_TTL, maxsize=saves.FAIR_MAXSIZE)
PADDY_STORE = TTLCache(ttl=saves.PADDY_TTL, maxsize=saves.PADDY_MAXSIZE)
# The Paddy sweep's last pass over the fouls, for /paddy/diagnostics' `fouls`.
LAST_RUN: dict = {}

MARKET = saves.PerTeamMarket("fouls", "team_fouls", STORE, PADDY_STORE, LAST_RUN)

FairFouls = saves.FairLine      # one team's fair "N or more fouls"
PaddyTeam = saves.PaddyLine     # Paddy's price for one team to commit n or more fouls


def store(entries: list[FairFouls], now: datetime | None = None) -> None:
    saves.store(entries, now, market=MARKET)


def store_paddy(entries: list[PaddyTeam], now: datetime | None = None) -> None:
    saves.store_paddy(entries, now, market=MARKET)


def fair_for_team(home: str, away: str, kickoff: datetime | str, side: str,
                  entries=None) -> dict[float, FairFouls]:
    """One team's fair lines, by line (N - 0.5): saves.fair_for_keeper's rule."""
    return saves.fair_for_keeper(home, away, kickoff, side, entries, market=MARKET)


def fouls_value(events: list[dict], min_edge: float, prices=None, fairs=None, *,
                now: datetime | None = None, record: bool = False) -> list[CardValueRow]:
    """Value rows for Paddy's "team to commit N or more fouls": saves.saves_value's rules."""
    return saves.saves_value(events, min_edge, prices, fairs, now=now, record=record,
                             market=MARKET)


def status(now: datetime | None = None) -> dict:
    """/paddy/diagnostics' `fouls`: the same keys as `saves` (saves.status)."""
    return saves.status(now, market=MARKET)
