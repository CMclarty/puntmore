"""Paddy Power's "most corners" / "most cards" three-ways and its goalkeeper
saves on a match page, for POST /api/paddy/most-prices.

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
                saves = SAVES_TYPE.fullmatch(str(m.get("marketType")))
                if saves:
                    kind, n = SAVES, int(saves.group(1))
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
        if m["market"] == SAVES:
            rows.extend(_saves_rows(m, mid, prices, home, away, ev.get("openDate"), now))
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


def _saves_rows(m, mid, prices, home, away, kickoff, now) -> list[dict]:
    """One row per keeper with a fresh price, each on its own: a runner named
    "<Team> Goalkeeper" whose team is exactly one of the match's two sides,
    and the only runner in the market on that side. Anything else is not a
    row (never a guess at the side)."""
    keepers = {}                                   # side -> [(team, selectionId)]
    for sel, name in m["runners"].items():
        if not isinstance(name, str) or not name.endswith(KEEPER):
            continue
        team = name[:-len(KEEPER)].strip()
        sides = [s for s, t in (("home", home), ("away", away)) if t == team]
        if len(sides) == 1:
            keepers.setdefault(sides[0], []).append((team, sel))
    rows = []
    for side, found in keepers.items():
        if len(found) != 1:
            continue                               # two runners on one side: neither is sent
        team, sel = found[0]
        seen = prices.get((mid, sel))
        if seen is None or now - seen[0] > PRICE_FRESH_S:
            continue
        rows.append({"home": home, "away": away, "kickoff": kickoff, "market": SAVES,
                     "side": side, "team": team, "n": m["n"], "price": round(seen[1], 4)})
    return rows
