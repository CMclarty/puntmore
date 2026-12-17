"""The Paddy (cards & corners) value feed — importable without FastAPI.

Moved out of routers/cards.py (Oct 2026) so the router, /state, the scheduler
and the cross-tool value feed (app/value/) all call one implementation.
"""
from ..schemas import CardFeedItem, CardFeedBet, CardFeedFair
from .laddered import compute_laddered_value
from .most import most_fairs, most_value
from .oddspapi import BOOK_LABELS, PADDY_POWER
from .fouls import fouls_value
from .saves import saves_value
from .sot import sot_value


def price_events(events, min_edge, book=PADDY_POWER, sweep=False):
    """Value rows from joined events, for `book` (Paddy Power, or William Hill
    for Hills). One entry point, so the router, the feed and the scheduler
    cannot diverge.

    - Every line the book quotes, priced off Pinnacle's fitted ladder, the
      team split, or Pinnacle's own rung where nothing fits (cards/laddered.py).
    - Paddy Power only, since the Scraper reads paddypower.com and its prices
      must never sit on another book: "most corners / cards" (Paddy's price
      from the Scraper, the fair from the team split, cards/most.py) and
      goalkeeper saves (Paddy's price from the Scraper, Bookie Bashing's fair,
      cards/saves.py), and team fouls (cards/fouls.py) and team shots on
      target (cards/sot.py) the same way.

    `sweep`: this is the Paddy sweep's pass (scheduler.sweep_cards), the one
    whose saves, fouls and SOT counts /paddy/diagnostics reports.
    """
    rows = compute_laddered_value(events, min_edge, book)
    if book == PADDY_POWER:
        rows += most_value(events, min_edge)
        rows += saves_value(events, min_edge, record=sweep)
        rows += fouls_value(events, min_edge, record=sweep)
        rows += sot_value(events, min_edge, record=sweep)
    rows.sort(key=lambda r: r.edge, reverse=True)
    return rows


PRIME_CHUNK = 4


def prime_fits(events, book) -> None:
    """Price `events` off the page so a page finds every fit cached (Hills:
    nothing else prices its board, and a fit is ~1.3 s a match, which a page
    paid in the request, 22 Nov 2026). In chunks of PRIME_CHUNK, each its own
    turn of the pricing lock, so Paddy's sweep and pages are never stuck
    behind a whole cold board; then once whole (all cached by now), so the
    diagnostics' counts are the board's, not the last chunk's."""
    from ..config import settings
    if not events:
        return
    for i in range(0, len(events), PRIME_CHUNK):
        price_events(events[i:i + PRIME_CHUNK], settings.cards_min_edge, book)
    price_events(events, settings.cards_min_edge, book)
    from . import fit_store
    fit_store.save()         # kept across a restart


def market_name(market_key: str) -> str:
    """corners | cards | goals | saves | fouls | sot | team_corners |
    team_cards, from whichever key a vendor used."""
    if market_key.startswith("most_"):
        return market_key
    if market_key.startswith("team_fouls_"):
        return "fouls"           # Paddy's team fouls (cards/fouls.py), ahead of the team lines
    if market_key.startswith("team_sot_"):
        return "sot"             # Paddy's team shots on target (cards/sot.py), likewise
    if market_key.startswith("team_"):
        return "team_corners" if "corners" in market_key else "team_cards"
    for word in ("corners", "cards", "goals", "saves"):
        if word in market_key:
            return word
    return market_key


def describe(bet) -> str:
    """The pick as the page and the Discord alert print it — "Over 9.5 corners",
    or "Arsenal Over 4.5 corners" for a team line, since there the match isn't
    the subject, "Brentford keeper 4+ saves" for a goalkeeper's saves and
    "Liverpool 10+ fouls" for a team's fouls, "Tottenham 5+ shots on target" for
    a team's shots on target. One decimal always: every line is an x.5 (pushes are never bet).
    """
    if bet.market_key.startswith("most_"):
        # A three-way: side is Home | Tie | Away, there is no line.
        who = {"Home": bet.home_team, "Away": bet.away_team}.get(bet.side, "Tie")
        return f"{who} most {bet.market_key.split('_', 1)[1]}"
    if bet.market_key.startswith("keeper_saves_"):
        # One goalkeeper's "N or more" (cards/saves.py): line is N - 0.5.
        team = bet.home_team if bet.market_key.endswith("_home") else bet.away_team
        return f"{team} keeper {round(bet.line + 0.5)}+ saves"
    if bet.market_key.startswith("team_fouls_"):
        # One team's "N or more fouls" (cards/fouls.py): line is N - 0.5.
        team = bet.home_team if bet.market_key.endswith("_home") else bet.away_team
        return f"{team} {round(bet.line + 0.5)}+ fouls"
    if bet.market_key.startswith("team_sot_"):
        # One team's "N or more shots on target" (cards/sot.py): line is N - 0.5.
        team = bet.home_team if bet.market_key.endswith("_home") else bet.away_team
        return f"{team} {round(bet.line + 0.5)}+ shots on target"
    if bet.market_key.startswith("team_"):
        team = bet.home_team if bet.market_key.endswith("_home") else bet.away_team
        kind = "corners" if "corners" in bet.market_key else "cards"
        return f"{team} {bet.side} {bet.line:.1f} {kind}"
    return f"{bet.side} {bet.line:.1f} {market_name(bet.market_key)}"


# Goalkeeper saves and team fouls are Callum's alone (Callum, 17 Dec 2026):
# served only to the grant "*", which no one else holds (security.is_admin).
OWNER_MARKETS = ("saves", "fouls")


def for_caller(items: list, perms: str) -> list:
    """A feed (or a board from history) as this caller may see it: without the
    owner's markets unless the caller is the owner, and without a game that
    leaves empty."""
    from ..security import is_admin
    if is_admin(perms):
        return items
    out = []
    for item in items:
        bets = [b for b in item.bets if b.market not in OWNER_MARKETS]
        if len(bets) == len(item.bets):
            out.append(item)
        elif bets or item.fairs:
            out.append(item.model_copy(update={
                "bets": bets, "best_value": max((b.value for b in bets), default=-1.0)}))
    out.sort(key=lambda x: -x.best_value)
    return out


def build_feed(client, min_edge: float) -> list[CardFeedItem]:
    """Cards/corners feed grouped by match, sorted by best value. Shared with /state."""
    if client is None:
        return []

    book = getattr(client, "book", PADDY_POWER)
    # A page reads what the sweep job holds where the source keeps it
    # (OddsPapiPaddySource.served_events); it never waits behind a sweep.
    events = getattr(client, "served_events", client.get_events)()
    bets = price_events(events, min_edge, book)

    groups: dict[str, dict] = {}

    def group(row):
        return groups.setdefault(row.event_id, {
            "event_id": row.event_id,
            "match": f"{row.home_team} vs {row.away_team}",
            "home": row.home_team,
            "away": row.away_team,
            "commence_time": row.commence_time,
            "sport_key": row.sport_key,
            "bets": [], "fairs": [],
        })

    for bet in bets:
        group(bet)["bets"].append(CardFeedBet(
            pick=describe(bet),
            odds=bet.paddy_odds,
            fair=bet.fair_odds,
            value=bet.edge,
            market=market_name(bet.market_key),
            line=bet.line,
            side=bet.side,
            basis=bet.basis,
        ))

    # Team to have most corners / cards (cards/most.py): where Paddy's price has
    # arrived from the desktop scraper the three-way is already in `bets`;
    # otherwise it rides along as a FAIR-only row, read against the terminal.
    # Paddy's only, like the priced rows: they are read against Paddy's terminal.
    priced = {(b.event_id, b.market_key) for b in bets if b.market_key.startswith("most_")}
    for fair in (most_fairs(events) if book == PADDY_POWER else []):
        if (fair.event_id, fair.market_key) in priced:
            continue
        kind = fair.market_key.split("_", 1)[1]
        for outcome, who in (("home", fair.home_team), ("tie", "Tie"), ("away", fair.away_team)):
            price = fair.fair(outcome)
            if price is not None:
                group(fair)["fairs"].append(CardFeedFair(
                    pick=f"{who} most {kind}", market=fair.market_key,
                    fair=price, basis=fair.basis,
                ))

    result = []
    for g in groups.values():
        g["bets"].sort(key=lambda b: -b.value)
        result.append(CardFeedItem(
            event_id=g["event_id"],
            match=g["match"],
            home=g["home"],
            away=g["away"],
            commence_time=g["commence_time"],
            sport_key=g["sport_key"],
            # A match with only fair three-ways has no value to rank by.
            best_value=max((b.value for b in g["bets"]), default=-1.0),
            bets=g["bets"],
            fairs=g["fairs"],
            # Per match where the source can say (odds-api.net fetches each
            # game on its own); else the source's oldest, as before.
            priced_at=(client.priced_at_for(g["event_id"]) if hasattr(client, "priced_at_for")
                       else getattr(client, "priced_at", None)),
        ))

    result.sort(key=lambda x: -x.best_value)
    return result


def diagnose(client) -> dict:
    """Why the cards screen is showing what it is showing.

    An empty screen has at least six distinct causes and they look identical
    from the outside — no fixtures near kickoff, Paddy Power not posting the
    market, no Pinnacle side to price against, ladders too thin to fit, or
    simply nothing clearing the value guards. The last of those is a SUCCESS
    and must not be mistaken for a broken tool.

    The counts come from whatever the last sweep actually did, so this reports
    the real pipeline rather than re-running it.
    """
    from . import fit_store, laddered

    sweep = dict(getattr(client, "last_sweep", {}) or {})
    # A fair side came with the sweep when it names one ("oddspapi:pinnacle",
    # "odds-api.net:pinnacle"); OddsPapi with ODDSPAPI_FAIR_BOOK blank names none.
    has_fair = bool(sweep.get("fair_source"))
    # OddsPapi's own wording, branches and hints are for an OddsPapi sweep only.
    oddspapi = sweep.get("source") == "oddspapi"
    book = getattr(client, "book", PADDY_POWER)
    name = BOOK_LABELS.get(book, book)
    priced = dict(laddered.LAST_RUNS.get(book) or {})

    if client is None:
        verdict = (
            "No cards client — ODDSPAPI_API_KEY is not set, so the bookmaker's "
            "prices are never fetched."
        )
    elif not sweep:
        verdict = "No sweep has run yet. Open the feed or wait for the 2-minute tick."
    elif sweep.get("budget_spent"):
        # odds-api.net only: its page fetches nothing more until the client's
        # UTC day rolls over, so "Still fetching" would never come true.
        vendor = sweep.get("source")
        if (sweep.get("requests_today") or 0) >= (sweep.get("request_budget") or 0):
            verdict = f"Today's {vendor} credits are spent; prices resume at 00:00 UTC."
        else:
            verdict = (f"Today's {vendor} credits for the board are spent (the last "
                       f"{sweep.get('credit_floor')} are kept for legs and settling); "
                       f"prices resume at 00:00 UTC.")
    elif sweep.get("pending", 0) > 0 and sweep.get("carried_paddy_prices", 0) == 0:
        # A background pass is still fetching the board (odds-api.net): not
        # "nothing there".
        verdict = (f"Still fetching {name}'s prices: {sweep['pending']} match(es) to come. "
                   f"Open the page again in a minute.")
    elif sweep.get("fixtures_in_window", 0) == 0:
        nxt = sweep.get("next_kickoff")
        verdict = (
            f"No fixture kicks off within {sweep.get('window_hours')}h, so nothing "
            f"was fetched. These markets are only posted near kickoff — this is "
            f"the normal state between matches, not a failure. "
            + (f"Next listed kickoff: {nxt}. " if nxt else
               "No upcoming fixture is listed in any covered competition. ")
        ).strip()
    elif oddspapi and sweep.get("carried_paddy_prices", 0) == 0 and any(
            e.startswith(book) and "FIXTURE_NOT_FOUND" in e for e in sweep.get("errors") or []):
        # OddsPapi answers "no fixtures" for the book across whole competitions:
        # it has no odds of any kind for it, not even the match result. Their
        # feed is empty, which is not the book declining to post the markets.
        verdict = (
            f"OddsPapi has no {name} odds at all on these competitions, not even "
            f"match result, though it lists {sweep.get('called')} fixture(s) "
            f"from other books. That's OddsPapi's {name} feed being empty, not "
            f"{name} skipping corners/cards. Raise it with OddsPapi (the plan "
            f"does include {book})."
        )
    elif sweep.get("carried_paddy_prices", 0) == 0:
        verdict = (
            f"{sweep.get('called')} fixture(s) called and NONE carried {name} "
            f"corners/cards prices. {name} is not posting these markets on "
            f"these fixtures yet."
            + ("" if book == PADDY_POWER or not oddspapi else
               f" If that never changes, check the OddsPapi plan covers {book}: "
               f"/oddspapi-check?book={book}.")
        )
    elif has_fair and sweep.get("carried_pinnacle_prices", 0) == 0:
        # OddsPapi fetches each book apart, so a non-book error is Pinnacle's;
        # an odds-api.net snapshot is both books at once, so it never is.
        errs = [e for e in sweep.get("errors") or [] if not e.startswith(book)] if oddspapi else []
        verdict = (
            f"{name} priced {sweep.get('carried_paddy_prices')} fixture(s), but "
            f"Pinnacle ({sweep.get('fair_source', '').split(':', 1)[-1]}) came back "
            + (f"with an error: {errs[0][:240]}" if errs else
               "with no corners/cards/goals lines on any of them — nothing to price against.")
        )
    elif not has_fair and not priced:
        # No fair side on the sweep AND nothing was ever priced: OddsPapi with
        # the fair book unset.
        verdict = (
            "No Pinnacle side to price against. Set ODDSPAPI_FAIR_BOOK — the fair "
            f"side comes from OddsPapi on the same fixture id as {name}'s."
        )
    else:
        verdict = None          # fair side fine — fall through to the pricing checks
    # Both books in hand: what the pricing made of them.
    if verdict is None and priced.get("ladders_fitted", 0) == 0:
        verdict = (
            f"No ladder was fittable — {priced.get('ladders_refused', 0)} refused. "
            f"A fixture needs at least 2 two-sided Pinnacle rungs."
        )
    elif verdict is None and priced.get("rows", 0) == 0:
        verdict = (
            f"WORKING: {priced.get('ladders_fitted')} ladder(s) fitted and "
            f"{priced.get('priceable_paddy_lines', 0)} {name} line(s) priced, "
            f"but none cleared the value guards. That is the tool doing its job — "
            f"most lines hold no edge."
        )
    elif verdict is None:
        verdict = f"{priced.get('rows')} value row(s) found."

    # The scheduler's sweep is Paddy's; another book's page sweeps on load.
    from ..scheduler import LAST_CARDS_ERROR as _last
    LAST_CARDS_ERROR = _last if book == PADDY_POWER else {}
    if LAST_CARDS_ERROR:
        verdict = f"The last sweep FAILED before pricing: {LAST_CARDS_ERROR['error']}"
    out = {
        "verdict": verdict,
        "sweep_error": dict(LAST_CARDS_ERROR) or None,
        "sweep": sweep,
        "pricing": priced,
        "fit_cache": fit_store.status(),
    }
    if book == PADDY_POWER:
        from . import fouls, saves, sot, wop
        out["saves"] = saves.status()      # goalkeeper saves (cards/saves.py)
        out["fouls"] = fouls.status()      # team fouls, the same keys (cards/fouls.py)
        out["sot"] = sot.status()          # team shots on target, the same keys (cards/sot.py)
        out["wop"] = wop.status()          # WOPs: Paddy's prices held, no fairs yet (cards/wop.py)
    return out
