"""Paddy Power's "most corners" / "most cards" three-ways, its goalkeeper
saves, its team fouls and its team shots on target on a match page, for POST
/api/paddy/most-prices.

Written from the 29 Oct 2026 capture (Chelsea v Man Utd, Corners and Cards &
Fouls tabs clicked; trimmed into tests/fixtures/pp_most/):

- Clicking a market tab makes the page fetch `event-page/v5`
  (apisms.paddypower.com/smspp/event-page/v5). Its `attachments.events`
  holds the match ({eventId, name: "Chelsea v Man Utd", openDate}) and its
  `attachments.markets` the tab's markets, keyed by marketId, each with
  marketType, marketStatus and runners[] ({selectionId, runnerName,
  runnerStatus, winRunnerOdds.trueOdds.decimalOdds.decimalOdds}).
- The two markets are CORNERS_MATCH_BET ("Corner Match Bet": home / Draw /
  away) and TEAM_TO_RECEIVE_THE_MOST_CARDS (home / away / Tie).
- After that the page polls `getMarketPrices` (smp.paddypower.com/.../
  readonly/v1/getMarketPrices): a list of {marketId, marketStatus,
  runnerDetails: [{selectionId, runnerStatus, winRunnerOdds...}]} - prices
  only, no names. It polls only the markets of the tab on screen: once Cards
  & Fouls is clicked, Corners is no longer refreshed. So a price is sent only
  while it is fresh (PRICE_FRESH_S), and the runner clicks the market tabs
  again now and then (`click.every_s`, behaviour.py) to bring each back.

Names and kickoff come from the event-page; the newest price for each
selection wins, whichever payload it came in. trueOdds is the fractional
price Paddy pays (8/15 = 1.5333), not the rounded display (1.53).

Goalkeeper saves (`keeper_saves`), written from the 26 Nov 2026 capture
(Betis v Rayo Vallecano, `ask` read: first load, nothing clicked; trimmed
into tests/fixtures/pp_most/5-*, 6-*):

- The arrival event-page carries GOALKEEPER_TO_MAKE_<N>_OR_MORE_SAVES for
  N = 3..10 ("Goalkeeper To Make N Or More Saves"), each with two runners
  "<Team> Goalkeeper"; its layout lists them on the Popular tab (the
  default) and Bet Builder, not on Corners or Cards & Fouls. Only that
  whole type is read: Paddy's catalogue also has first-half versions
  (..._SAVES_IN_THE_FIRST_HALF) and others, which are not.
- The larger of the page's first two getMarketPrices polls carried all
  eight saves markets. The capture spans two seconds, one poll of each, so
  it does not show how often they are polled, nor whether they still are
  once the sweep has clicked Corners or Cards (by the rule above, likely
  not). No tab is clicked for them: a saves price is sent only while fresh
  (PRICE_FRESH_S), like the rest. Their names come from the arrival
  event-page, which the tab keeps for its life (capture.py `first`), so a
  poll that still carries them gives rows however far the ring has rolled.
- One row per keeper per N, {home, away, kickoff, market: "keeper_saves",
  side, team, n, price}: the runner's team (its name less " Goalkeeper")
  must be exactly the event's home or away name, and the only runner on
  that side in the market, else no row. Each keeper stands alone: one
  suspended or nameless runner does not take the other's row, and a market
  with no runners is no rows, never a failed parse.

Team fouls (`team_fouls`; Callum, 2 Dec 2026: "in addition to the saves bets,
same process but for team fouls"), written from the 2 Dec 2026 sweep's samples
(Liverpool v Sunderland, Tottenham v Fulham, Newcastle v Man Utd; trimmed
into tests/fixtures/pp_most/7-*, 8-*):

- The same arrival event-page carries TEAM_TO_COMMIT_<N>_OR_MORE_FOULS ("Team
  To Commit 10 Or More Fouls"). Its layout lists N = 9..16 on the Popular
  tab (the default, where the saves are) and 8..16 on Bet Builder and Cards
  & Fouls; the arrival payloads held 9..16 and one later event-page 8..16:
  whatever is there is read. Each has two
  runners named by the team alone ("Liverpool"). Only that whole type is
  read: the player markets (PLAYER_TO_COMMIT_..._FOULS, PLAYER_TO_WIN_..._
  FOULS and their first-half versions) are not, nor any longer type.
- The page's later getMarketPrices polls carry them beside the saves, so
  they are read exactly as the saves are: no tab is clicked, sent only while
  fresh (PRICE_FRESH_S), named from the event-page the tab keeps.
- One row per team per N, {home, away, kickoff, market: "team_fouls", side,
  team, n, price}, by the saves' rule: the runner's name must be exactly the
  event's home or away name and the only runner on that side, else no row.
- Seen on 2 Dec 2026 only open markets, active runners and games not yet
  started: a suspended market or an inactive runner is read by the rule
  every market here keeps (no row), not from a seen page.

Team shots on target (`team_sot`; Callum, 2 Dec 2026: "Add team shots and
team shots on targets to the paddy tracker as before", and, 10 Dec 2026, "Go
live with team sot and team Fouls"), from the 9 Dec 2026 sweep's samples (Man
City v Chelsea; the arrival event-page trimmed into tests/fixtures/pp_most/9-*):

- Paddy's layout lists TEAM_TO_HAVE_<N>_OR_MORE_SHOTS_ON_TARGET ("Team To
  Have N Or More Shots On Target", N = 3..15) on the Shots tab only, and on Bet
  Builder for 3..6; the Popular tab, where the saves and fouls are, lists none
  and the arrival event-page carries none. So, unlike the saves and fouls,
  they come in only with a click on the Shots tab: a clicked page whose job's
  `market_tabs` has "Shots" (runner.py; the round still ends on Popular). The
  click's event-page is pinned (capture.py `mark`) and read here like any
  other; a watch page, never clicked, never gives a team SOT row. Back on
  Popular the page polls Popular's markets, so a SOT price is sent only while
  fresh (PRICE_FRESH_S) from the click that brought it, and the next click
  (`click.every_s`) brings it again.
- Two runners named by team alone (as the fouls), the price at runners[].
  winRunnerOdds.trueOdds.decimalOdds.decimalOdds: from the 2 Dec 2026 Shots
  payload (Tottenham v Fulham), which was rotated out of the samples before a
  fixture was cut from it. Owed: a fixture cut from a real Shots payload.
- One row per team per N, {home, away, kickoff, market: "team_sot", side,
  team, n, price}, by the saves' rule (exact team name, the only runner on its
  side). Only that whole type: not TEAM_TO_HAVE_<N>_OR_MORE_SHOTS (a team's
  shots), MATCH_SHOTS / MATCH_SHOTS_ON_TARGET, HOME_ / AWAY_TEAM_SHOTS_ON_
  TARGET_IN_EACH_HALF or any player's market.
"""
import json
import re
import time

PRICE_FRESH_S = 15 * 60
MARKETS = {"CORNERS_MATCH_BET": "most_corners",
           "TEAM_TO_RECEIVE_THE_MOST_CARDS": "most_cards"}
TIE_NAMES = {"draw", "tie"}
SAVES = "keeper_saves"
SAVES_TYPE = re.compile(r"GOALKEEPER_TO_MAKE_(\d+)_OR_MORE_SAVES")   # whole type only
KEEPER = " Goalkeeper"
FOULS = "team_fouls"
FOULS_TYPE = re.compile(r"TEAM_TO_COMMIT_(\d+)_OR_MORE_FOULS")    # whole type only
SOT = "team_sot"
# Whole type only (fullmatch): never TEAM_TO_HAVE_<N>_OR_MORE_SHOTS, the match's
# shots, the each-half markets or a player's.
SOT_TYPE = re.compile(r"TEAM_TO_HAVE_(\d+)_OR_MORE_SHOTS_ON_TARGET")
# The per-team markets: market kind -> the runner name's suffix after the team.
PER_TEAM = {SAVES: KEEPER, FOULS: "", SOT: ""}
PER_TEAM_TYPES = ((SAVES, SAVES_TYPE), (FOULS, FOULS_TYPE), (SOT, SOT_TYPE))


def _odds(runner) -> float | None:
    try:
        return float(runner["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"])
    except (KeyError, TypeError, ValueError):
        return None


def _payloads(capture):
    """Every kept payload, oldest first: the ring plus the pins (the
    event-page a click brought in may have rolled out of the ring) plus the
    tab's first event-page (capture.py `first`: the arrival, which alone
    names the saves)."""
    seen = {(r[0], r[2]): r[3] for r in getattr(capture, "first", ())}
    seen.update({(r[0], r[2]): r[3] for r in capture.pinned})
    seen.update({(r[0], r[2]): r[3] for r in capture.recent})
    return [(ts, url, text) for (ts, url), text in sorted(seen.items(), key=lambda kv: kv[0][0])]


def pp_most(page, capture, now=None) -> list[dict]:
    now = now or time.time()
    events: dict[str, dict] = {}       # eventId -> the event
    markets: dict[str, dict] = {}      # marketId -> {market, event, open, runners}
    prices: dict[tuple, tuple] = {}    # (marketId, selectionId) -> (ts, price)

    def price(mid, runner, ts):
        p = _odds(runner)
        if p is not None and runner.get("runnerStatus", "ACTIVE") == "ACTIVE":
            prices[(mid, runner.get("selectionId"))] = (ts, p)
        else:
            prices.pop((mid, runner.get("selectionId")), None)

    for ts, _url, text in _payloads(capture):
        if '"attachments"' not in text and '"runnerDetails"' not in text:
            continue
        try:
            body = json.loads(text)
        except ValueError:
            continue
        if isinstance(body, dict) and isinstance(body.get("attachments"), dict):
            att = body["attachments"]
            for eid, ev in (att.get("events") or {}).items():
                events[str(eid)] = ev
            for mid, m in (att.get("markets") or {}).items():
                kind, n = MARKETS.get(m.get("marketType")), None
                for per_team, pattern in PER_TEAM_TYPES:
                    got = pattern.fullmatch(str(m.get("marketType")))
                    if got:
                        kind, n = per_team, int(got.group(1))
                if not kind:
                    continue
                markets[mid] = {"market": kind, "n": n, "event": str(m.get("eventId")),
                                "open": m.get("marketStatus") == "OPEN",
                                "runners": {r.get("selectionId"): r.get("runnerName", "")
                                            for r in _runners(m, "runners")}}
                for r in _runners(m, "runners"):
                    price(mid, r, ts)
        elif isinstance(body, list):
            for m in body:
                if not isinstance(m, dict) or m.get("marketId") not in markets:
                    continue
                markets[m["marketId"]]["open"] = m.get("marketStatus") == "OPEN"
                for r in _runners(m, "runnerDetails"):
                    price(m["marketId"], r, ts)

    rows = []
    for mid, m in markets.items():
        ev = events.get(m["event"])
        if not m["open"] or not ev or " v " not in ev.get("name", ""):
            continue
        home, away = (s.strip() for s in ev["name"].split(" v ", 1))
        if m["market"] in PER_TEAM:
            rows.extend(_team_rows(m, mid, prices, home, away, ev.get("openDate"), now))
            continue
        got = {}
        for sel, name in m["runners"].items():
            seen = prices.get((mid, sel))
            if seen is None or now - seen[0] > PRICE_FRESH_S or not isinstance(name, str):
                continue                       # a nameless runner: that market is no row
            side = ("home" if name == home else "away" if name == away
                    else "tie" if name.lower() in TIE_NAMES else None)
            if side:
                got[side] = seen[1]
        if len(got) == 3:
            rows.append({"home": home, "away": away, "kickoff": ev.get("openDate"),
                         "market": m["market"], "home_price": round(got["home"], 4),
                         "tie_price": round(got["tie"], 4), "away_price": round(got["away"], 4)})
    return rows


def _runners(m, key) -> list[dict]:
    """A market's runners, or none when the payload has null or not a list."""
    got = m.get(key)
    return [r for r in got if isinstance(r, dict)] if isinstance(got, list) else []


def _team_rows(m, mid, prices, home, away, kickoff, now) -> list[dict]:
    """One row per team with a fresh price, each on its own: a runner named
    "<Team><suffix>" (saves: "<Team> Goalkeeper"; fouls, SOT: the team alone)
    whose team is exactly one of the match's two sides, and the only runner in
    the market on that side. Anything else is not a row (never a guess at
    the side)."""
    suffix = PER_TEAM[m["market"]]
    teams = {}                                     # side -> [(team, selectionId)]
    for sel, name in m["runners"].items():
        if not isinstance(name, str) or not name.endswith(suffix):
            continue
        team = name[:len(name) - len(suffix)].strip()
        sides = [s for s, t in (("home", home), ("away", away)) if t == team]
        if len(sides) == 1:
            teams.setdefault(sides[0], []).append((team, sel))
    rows = []
    for side, found in teams.items():
        if len(found) != 1:
            continue                               # two runners on one side: neither is sent
        team, sel = found[0]
        seen = prices.get((mid, sel))
        if seen is None or now - seen[0] > PRICE_FRESH_S:
            continue
        rows.append({"home": home, "away": away, "kickoff": kickoff, "market": m["market"],
                     "side": side, "team": team, "n": m["n"], "price": round(seen[1], 4)})
    return rows
