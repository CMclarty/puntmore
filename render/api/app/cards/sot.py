"""Team shots on target: Paddy Power's price for one team to have N or more
shots on target against Bookie Bashing's FAIR for the same team and N. Callum,
2 Dec 2026: "Add team shots and team shots on targets to the paddy tracker as
before", and, 10 Dec 2026, "Go live with team sot and team Fouls".

The team fouls' process (cards/fouls.py), so the goalkeeper saves' in every
respect, and the same code: cards/saves.py, over this module's `MARKET` (its
names and its own two stores and last pass, so a team's fouls fair never prices
its shots on target). What that module says about freshness (PADDY_MAX_AGE_S,
FAIR_MAX_AGE_S, a fair aged from its `fresh_at`), the join to the sweep's
fixtures, the odds limits (MIN_PADDY_ODDS, MAX_PADDY_ODDS), the minimum edge
and the misread rule (MAX_PLAUSIBLE_EDGE) holds here as written. The limits
are the saves' by the builder's call (as for fouls), not a decision of
Callum's for shots on target.

PADDY'S PRICE. Read off Paddy's match page by the Paddy sweep's parser
(scraper/parsers/pp_most.py): "Team To Have N Or More Shots On Target"
(TEAM_TO_HAVE_<N>_OR_MORE_SHOTS_ON_TARGET, N = 3..15 listed on 9 Dec 2026),
one row per team and N, posted in the same batches to /api/paddy/most-prices
(market `team_sot`: side, team, n, price). Unlike the saves and fouls they are
on Paddy's Shots tab, not Popular: only a page whose job clicks "Shots" sends
them. A team's plain shots are not read.

THE FAIR. Bookie Bashing's for that team and N, posted to /api/paddy/sot-fair,
one row per team's "N or more" with `line` = N - 0.5 exactly as the saves and
fouls fairs (routers/saves_ingest.py), or with `market` "sot" to
/api/paddy/team-fair, where the Scraper's `bb_team_stats` posts them (14 Dec 2026).

A row's market key is `team_sot_<side>` (the feed's `market` is "sot", its
`basis` "sot") and its pick "Tottenham 5+ shots on target", the team as the
fixture names it (cards/feed.py::describe). A fair with no Paddy price makes
no entry.
"""
from datetime import datetime

from ..ttl_cache import TTLCache
from . import saves
from .value import CardValueRow

STORE = TTLCache(ttl=saves.FAIR_TTL, maxsize=saves.FAIR_MAXSIZE)
PADDY_STORE = TTLCache(ttl=saves.PADDY_TTL, maxsize=saves.PADDY_MAXSIZE)
# The Paddy sweep's last pass over the team SOT, for /paddy/diagnostics' `sot`.
LAST_RUN: dict = {}

MARKET = saves.PerTeamMarket("sot", "team_sot", STORE, PADDY_STORE, LAST_RUN)

FairSot = saves.FairLine        # one team's fair "N or more shots on target"
PaddyTeam = saves.PaddyLine     # Paddy's price for one team to have n or more shots on target


def store(entries: list[FairSot], now: datetime | None = None) -> None:
    saves.store(entries, now, market=MARKET)


def store_paddy(entries: list[PaddyTeam], now: datetime | None = None) -> None:
    saves.store_paddy(entries, now, market=MARKET)


def fair_for_team(home: str, away: str, kickoff: datetime | str, side: str,
                  entries=None) -> dict[float, FairSot]:
    """One team's fair lines, by line (N - 0.5): saves.fair_for_keeper's rule."""
    return saves.fair_for_keeper(home, away, kickoff, side, entries, market=MARKET)


def sot_value(events: list[dict], min_edge: float, prices=None, fairs=None, *,
              now: datetime | None = None, record: bool = False) -> list[CardValueRow]:
    """Value rows for Paddy's "team to have N or more shots on target":
    saves.saves_value's rules."""
    return saves.saves_value(events, min_edge, prices, fairs, now=now, record=record,
                             market=MARKET)


def status(now: datetime | None = None) -> dict:
    """/paddy/diagnostics' `sot`: the same keys as `saves` (saves.status)."""
    return saves.status(now, market=MARKET)
