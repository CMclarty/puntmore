"""Paddy Power's "most corners" / "most cards" three-ways, its goalkeeper
saves, its team fouls, its team shots on target and three of its WOPs on a
match page, for POST /api/paddy/most-prices.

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
price Paddy pays (8/15 = 1.5333), not the rounded display (1.53). Every
per-team and WOP row carries `fresh_at` (14 Dec 2026): when the payload its
price came in arrived (ISO 8601, UTC), which Render ages the price from, so a
price resent each minute is never newer on Render than when it was read.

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
  eight saves markets. How often: the sweep's samples of 14 Dec 2026 (one
  game, Hull v Tottenham) show Popular's two calls about every 5 s, the
  saves in one and the fouls in the other, and both polled again once a
  click round is back on Popular (fixture 16-*, 07:28:50, half an hour after
  the page's first round). No tab is clicked for them: a saves price is sent only while fresh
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
  `market_tabs` has "Shots" (runner.py; the round still ends on Popular); a
  watch page, never clicked, never gives a team SOT row.
- Seen on ONE game (the 14 Dec 2026 samples, Hull v Tottenham, three page
  loads; fixtures/pp_most/12-* to 16-*), not proven as Paddy's rule: Paddy's
  page fetches the Shots event-page on the FIRST click on Shots only; it
  names the SOT markets (N = 3..15). While Shots is on screen the page polls
  their prices (getMarketPrices, about every 5 s, N = 3..13; 14 and 15 were
  never polled on that game), on the first click and on every later one (a
  poll 2 s after the click; the round's status says "Shots clicked, nothing
  new", no new market list). Back on Popular it polls Popular's markets
  alone, so the SOT is re-priced only in the polls after a Shots click.
  At Paddy's ~1 MB every 5 s the ring and the pins had let the Shots
  event-page go within two minutes, so nothing named the SOT markets after
  that and every later Shots poll was dropped: SOT rows went out for about
  a minute after a page was opened and then never again (until 14 Dec 2026).
  Now the capture keeps, per market tab clicked, its newest event-page and
  its newest price polls for the tab's life (capture.py `clicked`), read
  here like any other payload. So each round's Shots poll prices the SOT
  afresh, and between rounds the last poll's price is sent with its own time
  (`fresh_at`) until it is PRICE_FRESH_S old; a round that brings no poll
  refreshes nothing, and the price goes at its own age. Rounds come every
  `click.every_s` (8 to 14 minutes at the default), but the loop clicks one
  page's round at a time: with several clicked pages (and watch pages to
  load) a round can run late, and that page's SOT rows then drop until its
  next round, never sent as newer than they are. A click round that leaves
  a job's market tab with no market list held is said in the job's status
  and log ("clicked, no market list kept"; runner.py).
- Two runners named by team alone (as the fouls), the price at runners[].
  winRunnerOdds.trueOdds.decimalOdds.decimalOdds on the event-page and
  runnerDetails[] on a poll: as the fouls', seen on the 14 Dec 2026 payloads.
- One row per team per N, {home, away, kickoff, market: "team_sot", side,
  team, n, price, fresh_at}, by the saves' rule (exact team name, the only runner on its
  side). Only that whole type: not TEAM_TO_HAVE_<N>_OR_MORE_SHOTS (a team's
  shots), MATCH_SHOTS / MATCH_SHOTS_ON_TARGET, HOME_ / AWAY_TEAM_SHOTS_ON_
  TARGET_IN_EACH_HALF or any player's market.

WOPs (`wop`, "What Odds Paddy": Paddy's prebuilt bet builders; Callum, 12 Dec
2026, the saves', fouls' and shots on target's path: "I like that approach"),
from the 11 Dec 2026 sweep's samples (nine Premier League games; Liverpool v
Leeds cut into tests/fixtures/pp_most/10-*, 11-*; a tenth, Hull v Tottenham,
carried no WOP market, which is no row):

- The arrival event-page carries five WOP markets, marketName "#WhatOddsPaddy
  - Featured", "- Up to 9/1", "- 10/1 to 24/1", "- 25/1 to 79/1" and "- 80/1
  +", marketType PRE_MATCH_COMBO_-_<the same>, 75 to 150 runners a game in
  all, each runner one WOP: its runnerName is the bet's text, its price at
  winRunnerOdds.trueOdds.decimalOdds.decimalOdds. Paddy's layout lists them
  on the Popular tab, where the saves and fouls are. The page's later
  getMarketPrices polls carry all five markets beside the saves and fouls, so
  they are read as those are: no tab is clicked, sent only while fresh
  (PRICE_FRESH_S), named from the event-page the tab keeps; a watch page
  gives them too. A market is a WOP market only by both its name and its type.
- Three WOPs per team are read (`wop_of`), each by the text Paddy gave it on
  every one of the nine games, case aside and spaces folded, and no other:
    1g5c    "<Team> scores 1+ goals & 5+ <Team> corners"
    2g6c    "<Team> scores 2+ goals & 6+ <Team> corners"
    1g5c2k  "<Team> to Score 1+ Goals; <Team> 5+ Corners & <Other> 2+ Cards"
  <Team> must be one of the event's two names (the same team both times; the
  fouls' rule, exact but for case: Paddy's runner text named every team as its
  event does, "Man Utd", "Nottm Forest", "Aston Villa"), <Other> the other one.
  Near misses on the same page ("... 2+ Goals; ... 5+ Corners & ... 2+ Cards",
  "... in Each Half", "... 3+ goals & 7+ ... corners") are not read.
- An ACTIVE runner with a price above 1 in an OPEN market only. The same WOP
  listed in two markets (not seen on 11 Dec 2026) is one row when the prices
  agree and no row when they differ.
- One row per team per WOP, {home, away, kickoff, market: "wop", side, team,
  wop, price}: `side` and `team` the team scoring (and winning the corners).
"""
import json
import re
import time
from datetime import datetime, timezone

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
WOP = "wop"
WOP_NAME = "#WhatOddsPaddy - "         # the five markets' names start so ...
WOP_TYPE = "PRE_MATCH_COMBO_"          # ... and their types so
# The three WOPs read, by the runner's whole text (fullmatch, any case, spaces
# folded); the named groups are the teams it names.
WOP_SHAPES = (
    (re.compile(r"(?P<goals>.+) scores 1\+ goals & 5\+ (?P<corners>.+) corners", re.I), "1g5c"),
    (re.compile(r"(?P<goals>.+) scores 2\+ goals & 6\+ (?P<corners>.+) corners", re.I), "2g6c"),
    (re.compile(r"(?P<goals>.+) to score 1\+ goals; (?P<corners>.+) 5\+ corners & (?P<cards>.+) 2\+ cards",
                re.I), "1g5c2k"),
)


def _odds(runner) -> float | None:
    try:
        return float(runner["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"])
    except (KeyError, TypeError, ValueError):
        return None


def _payloads(capture):
    """Every kept payload, oldest first: the ring plus the pins (the
    event-page a click brought in may have rolled out of the ring) plus the
    tab's first event-page (capture.py `first`: the arrival, which alone
    names the saves) plus what each market tab's clicks brought, kept for
    the tab's life (capture.py `clicked`: the Shots event-page, which alone
    names the team SOT, and the newest Shots price polls)."""
    seen = {(r[0], r[2]): r[3] for r in getattr(capture, "first", ())}
    seen.update({(r[0], r[2]): r[3] for r in getattr(capture, "clicked", ())})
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
                if _is_wop(m):
                    kind = WOP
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

    rows, wops = [], []
    for mid, m in markets.items():
        ev = events.get(m["event"])
        if not m["open"] or not ev or " v " not in ev.get("name", ""):
            continue
        home, away = (s.strip() for s in ev["name"].split(" v ", 1))
        if m["market"] == WOP:
            wops.append((mid, m, home, away, ev.get("openDate")))
            continue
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
    rows.extend(_wop_rows(wops, prices, now))
    return rows


def _is_wop(m) -> bool:
    return (str(m.get("marketName") or "").startswith(WOP_NAME)
            and str(m.get("marketType") or "").startswith(WOP_TYPE))


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def wop_of(name, home: str, away: str) -> tuple[str, str, str] | None:
    """(side, team, wop) when the runner's text is one of the three WOPs read
    for one of the event's two teams, else None. The goals and the corners are
    the same team's; in 1g5c2k the cards are the other team's. Never a guess:
    a name that is not exactly (case aside) the event's is no WOP."""
    if not isinstance(name, str):
        return None
    text = " ".join(name.split())
    teams = {"home": home, "away": away}
    for pattern, wop in WOP_SHAPES:
        got = pattern.fullmatch(text)
        if not got:
            continue
        sides = [s for s, t in teams.items() if _same(got["goals"], t)]
        if len(sides) != 1 or not _same(got["corners"], teams[sides[0]]):
            return None
        other = "away" if sides[0] == "home" else "home"
        if "cards" in got.groupdict() and not _same(got["cards"], teams[other]):
            return None
        return sides[0], teams[sides[0]], wop
    return None


def _wop_rows(wops, prices, now) -> list[dict]:
    """One row per team per WOP read, from the event's open WOP markets: a
    fresh price above 1 for an active runner. The same WOP in two markets is
    one row when their prices agree and none when they differ."""
    seen: dict[tuple, tuple[dict, set, list]] = {}  # (event, side, wop) -> (row, prices, times)
    for mid, m, home, away, kickoff in wops:
        for sel, name in m["runners"].items():
            got = wop_of(name, home, away)
            price = prices.get((mid, sel))
            if not got or price is None or now - price[0] > PRICE_FRESH_S or price[1] <= 1:
                continue
            side, team, wop = got
            row, found, times = seen.setdefault((m["event"], side, wop), (
                {"home": home, "away": away, "kickoff": kickoff, "market": WOP, "side": side,
                 "team": team, "wop": wop}, set(), []))
            found.add(round(price[1], 4))
            times.append(price[0])
    return [{**row, "price": found.pop(), "fresh_at": _iso(min(times))}
            for row, found, times in seen.values() if len(found) == 1]


def _iso(ts: float) -> str:
    """A price's time (when the payload carrying it arrived), ISO 8601 UTC."""
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
                     "side": side, "team": team, "n": m["n"], "price": round(seen[1], 4),
                     "fresh_at": _iso(seen[0])})
    return rows
