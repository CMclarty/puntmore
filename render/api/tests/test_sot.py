"""Team shots on target (cards/sot.py; Callum, 2 Dec 2026: "Add team shots and
team shots on targets to the paddy tracker as before"; 10 Dec 2026: "Go live with
team sot and team Fouls"): Paddy Power's price for one team to have N or more
shots on target (the Paddy sweep, /paddy/most-prices, `team_sot`) against Bookie
Bashing's fair for that team and N (/paddy/sot-fair). The fouls' process, so the
saves' (cards/saves.py), on stores of its own."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import fouls, saves, sot
from app.config import settings
from app.routers import saves_ingest

KO = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
T0 = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _empty_stores():
    for m in (sot, fouls, saves):
        m.STORE.clear()
        m.PADDY_STORE.clear()
        m.LAST_RUN.clear()
    yield
    for m in (sot, fouls, saves):
        m.STORE.clear()
        m.PADDY_STORE.clear()
        m.LAST_RUN.clear()


def _event(home="Tottenham", away="Fulham", ko="2026-12-02T20:00:00Z", book="paddypower"):
    return {"id": "fx1", "home_team": home, "away_team": away, "commence_time": ko,
            "sport_key": "soccer_epl", "bookmakers": [{"key": book, "markets": []}]}


def _paddy(home="Tottenham", away="Fulham", side="away", n=10, price=1.5, ko=KO, team=None,
           received=None):
    return sot.PaddyTeam(home, away, ko, side, team or (home if side == "home" else away), n,
                           price, received=received or datetime.now(timezone.utc))


def _fair(home="Tottenham", away="Fulham", side="away", line=9.5, over=1.25, ko=KO, received=None):
    return sot.FairSot(home, away, ko, side, line, over, 1 / (1 - 1 / over),
                           received=received or datetime.now(timezone.utc))


# --- the value: the saves' rules, on the SOT's own stores --- ------------------------

def test_a_paddy_sot_price_is_valued_against_the_fair_for_that_team_at_n_minus_a_half():
    rows = sot.sot_value([_event()], 0.0, prices=[_paddy(n=10, price=1.5)],
                             fairs=[_fair(line=9.5, over=1.25)])
    assert len(rows) == 1
    r = rows[0]
    assert (r.event_id, r.market_key, r.side, r.line) == ("fx1", "team_sot_away", "Over", 9.5)
    assert (r.paddy_odds, r.fair_odds, r.pinnacle_odds, r.pinnacle_margin) == (1.5, 1.25, 1.25, 0.0)
    assert r.edge == round(1.5 / 1.25 - 1, 4) and r.basis == "sot"


def test_the_fair_is_the_same_teams_at_the_same_line():
    fairs = [_fair(side="home", line=9.5, over=1.2), _fair(side="away", line=10.5, over=1.2)]
    assert sot.sot_value([_event()], -1.0, prices=[_paddy(side="away", n=10)], fairs=fairs) == []
    rows = sot.sot_value([_event()], -1.0, prices=[_paddy(side="home", n=10)], fairs=fairs)
    assert [(r.market_key, r.line) for r in rows] == [("team_sot_home", 9.5)]


def test_the_minimum_edge_odds_limits_and_misread_rule_are_the_saves():
    args = dict(fairs=[_fair(over=2.0)])
    assert sot.sot_value([_event()], 0.06, prices=[_paddy(price=2.1)], **args) == []
    assert len(sot.sot_value([_event()], 0.05, prices=[_paddy(price=2.1)], **args)) == 1
    # Paddy's price from 1.1 to 10 only; an edge above +100% is a misread
    rows = sot.sot_value([_event()], -1.0, record=True,
                             prices=[_paddy(n=10, price=1.05), _paddy(n=11, price=4.5),
                                     _paddy(n=12, price=4.0)],
                             fairs=[_fair(line=9.5, over=1.0001 + 0.05), _fair(line=10.5, over=2.0),
                                    _fair(line=11.5, over=2.0)])
    assert [r.paddy_odds for r in rows] == [4.0]
    assert (sot.LAST_RUN["outside_odds_limits"], sot.LAST_RUN["implausible"]) == (1, 1)


def test_freshness_is_the_saves():
    fair = _fair(received=T0)
    fresh = _paddy(received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S - 1))
    stale = _paddy(received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S + 1))
    assert len(sot.sot_value([_event()], 0.0, prices=[fresh], fairs=[fair], now=T0)) == 1
    assert sot.sot_value([_event()], 0.0, prices=[stale], fairs=[fair], now=T0) == []
    old_fair = _fair(received=T0 - timedelta(seconds=saves.FAIR_MAX_AGE_S + 1))
    assert sot.sot_value([_event()], 0.0, prices=[_paddy(received=T0)], fairs=[old_fair],
                             now=T0) == []


def test_a_derby_reversed_joins_nothing():
    event = _event(home="Manchester City", away="Manchester United")
    ok_p = _paddy(home="Manchester City", away="Manchester United", side="home", price=1.5)
    ok_f = _fair(home="Manchester City", away="Manchester United", side="home", over=1.25)
    rev_p = _paddy(home="Manchester United", away="Manchester City", side="away",
                   team="Manchester City", price=1.5)
    assert len(sot.sot_value([event], 0.0, prices=[ok_p], fairs=[ok_f])) == 1
    assert sot.sot_value([event], 0.0, prices=[rev_p], fairs=[ok_f]) == []


def test_saves_fouls_and_sot_never_price_each_other():
    """A keeper's 10+ saves fair, a team's 10+ fouls fair and its 10+ shots on
    target fair are three things: each market keeps its own two stores."""
    saves.store([saves.FairSaves("Tottenham", "Fulham", KO, "away", 9.5, 1.25, 5.0)])
    saves.store_paddy([saves.PaddyKeeper("Tottenham", "Fulham", KO, "away", "Fulham", 10, 1.5)])
    fouls.store([fouls.FairFouls("Tottenham", "Fulham", KO, "away", 9.5, 1.25, 5.0)])
    fouls.store_paddy([fouls.PaddyTeam("Tottenham", "Fulham", KO, "away", "Fulham", 10, 1.5)])
    assert sot.sot_value([_event()], -1.0) == []
    assert [r.market_key for r in saves.saves_value([_event()], -1.0)] == ["keeper_saves_away"]
    assert [r.market_key for r in fouls.fouls_value([_event()], -1.0)] == ["team_fouls_away"]
    for m in (saves, fouls):
        m.STORE.clear()
        m.PADDY_STORE.clear()
    sot.store([_fair()])
    sot.store_paddy([_paddy()])
    assert saves.saves_value([_event()], -1.0) == [] and fouls.fouls_value([_event()], -1.0) == []
    assert [r.market_key for r in sot.sot_value([_event()], -1.0)] == ["team_sot_away"]


def test_the_sot_pass_is_recorded_apart_from_the_saves_and_fouls():
    sot.store([_fair()])
    sot.store_paddy([_paddy(), _paddy(home="Leeds", away="Fulham")])
    from app.cards.feed import price_events
    price_events([_event()], -0.5, sweep=True)
    assert (sot.LAST_RUN["matched"], sot.LAST_RUN["paired"], sot.LAST_RUN["rows"]) == (1, 1, 1)
    assert sot.LAST_RUN["unmatched"] == ["Leeds v Fulham"]
    assert (saves.LAST_RUN["paddy_prices"], saves.LAST_RUN["rows"]) == (0, 0)
    assert (fouls.LAST_RUN["paddy_prices"], fouls.LAST_RUN["rows"]) == (0, 0)


# --- the feed, the board kept, the diagnostics -----------------------------------

def test_sot_rows_reach_the_feed_with_the_team_in_the_pick():
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event()]

    sot.store_paddy([_paddy(side="home", n=5, price=1.5)])
    sot.store([_fair(side="home", line=4.5, over=1.25)])
    item = next(i for i in build_feed(_Client(), 0.0) if i.event_id == "fx1")
    bet = next(b for b in item.bets if b.market == "sot")
    assert (bet.pick, bet.odds, bet.fair, bet.line, bet.side, bet.basis) == (
        "Tottenham 5+ shots on target", 1.5, 1.25, 4.5, "Over", "sot")
    assert not any(f.market == "sot" for f in item.fairs)       # no fair-only SOT rows


def test_sot_rows_are_paddys_only():
    from app.cards.feed import price_events
    sot.store_paddy([_paddy()])
    sot.store([_fair()])
    assert [r.market_key for r in price_events([_event()], 0.0)] == ["team_sot_away"]
    assert price_events([_event(book="williamhill")], 0.0, book="williamhill") == []


def test_market_name_and_pick_for_both_sides():
    from app.cards.feed import describe, market_name
    for side, team in (("home", "Tottenham"), ("away", "Fulham")):
        (r,) = sot.sot_value([_event()], -1.0, prices=[_paddy(side=side, n=16, price=4.0)],
                                 fairs=[_fair(side=side, line=15.5, over=3.5)])
        assert market_name(r.market_key) == "sot"
        assert describe(r) == f"{team} 16+ shots on target"


def test_the_board_kept_serves_a_sot_line_back():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.cards import history
    from app.database import Base
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    history.reset()
    db = sessionmaker(bind=engine)()
    (r,) = sot.sot_value([_event()], -1.0, prices=[_paddy(n=12, price=2.0)],
                             fairs=[_fair(line=11.5, over=1.8)])
    now = datetime(2026, 12, 2, 12, 0)
    assert history.record(db, [r], now) == 1
    (game,) = history.board_at(db, now + timedelta(minutes=5))
    (bet,) = game.bets
    assert (bet.pick, bet.market, bet.line, bet.odds, bet.fair, bet.basis) == (
        "Fulham 12+ shots on target", "sot", 11.5, 2.0, 1.8, "sot")


def test_the_diagnostics_carry_a_sot_section_beside_the_saves_and_fouls():
    from app.cards.feed import diagnose

    class _Client:
        last_sweep = {}
        book = "paddypower"

    now = datetime.now(timezone.utc)
    sot.store_paddy([_paddy()], now=now - timedelta(minutes=3))
    sot.store([_fair(), _fair(line=10.5)], now=now - timedelta(minutes=30))
    sot.sot_value([_event()], 0.0, record=True, now=now)
    got = diagnose(_Client())
    assert set(got["sot"]) == set(got["saves"]) == set(got["fouls"])
    f = got["sot"]
    assert (f["paddy_prices_held"], f["fairs_held"], f["matched"], f["paired"], f["rows"]) == (1, 2, 1, 1, 1)
    assert (f["paddy_max_age_s"], f["fair_max_age_s"]) == (saves.PADDY_MAX_AGE_S, saves.FAIR_MAX_AGE_S)
    assert got["saves"]["paddy_prices_held"] == got["fouls"]["paddy_prices_held"] == 0


def test_a_sweep_alerts_one_sot_bet_per_team(monkeypatch):
    from app import scheduler as sched
    monkeypatch.setattr(settings, "cards_discord_alerts", True)
    sched._cards_notified.clear()
    soon = datetime.now(timezone.utc) + timedelta(hours=2)

    class _Client:
        def get_events(self):
            return [_event(ko=soon.isoformat())]

    class _Notifier:
        def __init__(self):
            self.sent = []

        def send(self, message):
            self.sent.append(message)

    sot.store_paddy([_paddy(n=10, price=1.4, ko=soon), _paddy(n=11, price=1.8, ko=soon)])
    sot.store([_fair(line=9.5, over=1.25, ko=soon), _fair(line=10.5, over=1.5, ko=soon)])
    notifier = _Notifier()
    sched.sweep_cards(_Client(), notifier)
    sched._cards_notified.clear()
    lines = [ln for ln in notifier.sent[0].splitlines() if "shots on target" in ln]
    assert len(lines) == 1 and "Fulham 11+ shots on target" in lines[0]      # +20% beats +12%


# --- the ingest: /paddy/sot-fair and Paddy's rows on /paddy/most-prices ------------

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "k-123")
    app = FastAPI()
    app.include_router(saves_ingest.router, prefix="/paddy")
    return TestClient(app)


H = {"X-API-Key": "k-123"}


def _row(**extra):
    return {"home": "Tottenham", "away": "Fulham", "kickoff": "2026-12-02T20:00:00Z",
            "team": "Fulham", "side": "away", "line": 9.5, "over": 1.25, **extra}


def test_the_sot_fair_route_needs_the_ingest_key(client):
    assert client.post("/paddy/sot-fair", json={"prices": []}).status_code == 401
    assert client.post("/paddy/sot-fair", json={"prices": []}, headers=H).status_code == 200


def test_the_sot_fair_route_stores_a_teams_lines_in_the_sot_store(client):
    r = client.post("/paddy/sot-fair", headers=H, json={"prices": [
        _row(), _row(line=10.5, over=1.6), _row(side="home", team="Tottenham", line=9.5, over=1.15)]})
    assert r.json() == {"stored": 3, "rejected": []}
    assert len(sot.STORE) == 3 and len(saves.STORE) == 0
    away = sot.fair_for_team("Tottenham", "Fulham", KO, "away")
    assert {line: e.over for line, e in away.items()} == {9.5: 1.25, 10.5: 1.6}
    assert away[9.5].team == "Fulham" and away[9.5].under == pytest.approx(1 / (1 - 1 / 1.25))


def test_the_sot_fair_route_refuses_row_by_row_as_the_saves_route_does(client):
    no_side = {k: v for k, v in _row().items() if k not in ("side", "team")}
    r = client.post("/paddy/sot-fair", headers=H, json={"prices": [
        _row(), no_side, _row(team="Tottenham"), _row(kickoff="not a time"),
        _row(line=10.5, fresh_at="yesterday"), _row(line=11.5, over=1.8, under=1.8)]})
    assert r.status_code == 200
    assert r.json()["stored"] == 1
    assert [x["reason"] for x in r.json()["rejected"]] == [
        "no side: a team's line is needed", "team Tottenham is not the away side",
        "kickoff unreadable", "fresh_at unreadable",
        "no fair price, or over/under not a fair pair"]


def test_a_sot_fair_is_aged_from_fresh_at(client):
    now = datetime.now(timezone.utc)
    made = now - timedelta(seconds=saves.FAIR_MAX_AGE_S - 60)
    client.post("/paddy/sot-fair", headers=H,
                json={"prices": [_row(fresh_at=made.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    (entry,) = sot.STORE.values()
    assert abs((entry.received - made).total_seconds()) < 1
    later = now + timedelta(seconds=120)
    assert sot.sot_value([_event()], 0.0, now=later,
                             prices=[_paddy(n=10, price=1.5, received=later)]) == []
    client.post("/paddy/sot-fair", headers=H, json={"prices": [_row()]})     # no fresh_at: the post
    (entry,) = sot.STORE.values()
    assert entry.made is None and entry.received >= now


def _team_sot(**over):
    row = {"home": "Tottenham", "away": "Fulham", "kickoff": "2026-12-02T20:00:00.000Z",
           "market": "team_sot", "side": "away", "team": "Fulham", "n": 5, "price": 1.2857}
    row.update(over)
    return row


def _keeper(**over):
    row = {"home": "Tottenham", "away": "Fulham", "kickoff": "2026-12-02T20:00:00.000Z",
           "market": "keeper_saves", "side": "away", "team": "Fulham", "n": 4, "price": 1.5714}
    row.update(over)
    return row


def test_paddys_sot_rows_ride_in_the_most_posts_beside_the_saves_and_fouls(client):
    """The Paddy sweep's parser posts its rows unchanged: the shape pp_most writes."""
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [
        _keeper(), _team_sot(), _team_sot(side="home", team="Tottenham", n=14, price=3.75),
        _team_sot(market="team_fouls", n=11, price=1.5)]})
    assert r.json() == {"stored": 4, "rejected": []}
    held = sorted((p.side, p.team, p.n, p.price) for p in sot.PADDY_STORE.values())
    assert held == [("away", "Fulham", 5, 1.2857), ("home", "Tottenham", 14, 3.75)]
    assert [(p.n, p.price) for p in saves.PADDY_STORE.values()] == [(4, 1.5714)]
    assert [(p.n, p.price) for p in fouls.PADDY_STORE.values()] == [(11, 1.5)]


def test_a_bad_sot_row_is_named_and_never_costs_the_good_rows(client):
    bad = [_team_sot(n=0), _team_sot(n=31), _team_sot(price=1.0), _team_sot(side="draw"),
           _team_sot(kickoff="not a time"), _team_sot(team="Tottenham")]
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_keeper(), *bad, _team_sot()]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["stored"] == 2
    reasons = [x["reason"] for x in out["rejected"]]
    assert [x.split(":")[:2] for x in reasons[:4]] == [
        ["sot", " n"], ["sot", " n"], ["sot", " price"], ["sot", " side"]]
    assert reasons[4:] == ["kickoff unreadable", "sot: team Tottenham is not the away side"]
    assert len(sot.PADDY_STORE) == 1 and len(saves.PADDY_STORE) == 1


# --- Paddy's price aged from when it was read (14 Dec 2026) -------------------------
# The Paddy sweep re-reads a team's SOT prices only when it clicks Shots (about
# every 8 to 14 minutes) and resends the last read each minute in between. Each
# row says when its price was read (`fresh_at`); Render ages it from that, not
# from the post, so a price is never shown as newer than it is.

def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_a_paddy_sot_price_is_aged_from_when_it_was_read(client):
    now = datetime.now(timezone.utc)
    read = now - timedelta(seconds=600)
    r = client.post("/paddy/most-prices", headers=H,
                    json={"prices": [_team_sot(fresh_at=_iso(read))]})
    assert r.json() == {"stored": 1, "rejected": []}
    (held,) = sot.PADDY_STORE.values()
    assert abs((held.received - read).total_seconds()) < 1 and held.made is not None
    status = sot.status(now)
    assert 599 <= status["paddy_age_s"]["oldest"] <= 601
    # resent unchanged a minute later: still as old as the read, not a minute
    client.post("/paddy/most-prices", headers=H, json={"prices": [_team_sot(fresh_at=_iso(read))]})
    (held,) = sot.PADDY_STORE.values()
    assert abs((held.received - read).total_seconds()) < 1


def test_a_paddy_price_read_past_the_max_age_is_never_priced(client):
    now = datetime.now(timezone.utc)
    read = now - timedelta(seconds=saves.PADDY_MAX_AGE_S + 30)
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(n=10, price=1.5, fresh_at=_iso(read))]})
    sot.store([_fair()], now)
    assert sot.sot_value([_event()], 0.0, now=now) == []
    assert sot.sot_value([_event()], 0.0, now=now,
                         prices=[_paddy(n=10, price=1.5, received=now)]) != []


def test_a_paddy_row_with_no_fresh_at_is_aged_from_its_post_and_a_bad_one_refused(client):
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [
        _team_sot(), _team_sot(n=6, fresh_at="yesterday"), _keeper(fresh_at="later"),
        _team_sot(n=7, fresh_at=_iso(datetime.now(timezone.utc) + timedelta(hours=1)))]})
    out = r.json()
    assert out["stored"] == 2
    assert [x["reason"] for x in out["rejected"]] == ["sot: fresh_at unreadable",
                                                      "saves: fresh_at unreadable"]
    now = datetime.now(timezone.utc)
    by_n = {p.n: p for p in sot.PADDY_STORE.values()}
    assert by_n[5].made is None and (now - by_n[5].received).total_seconds() < 5
    assert by_n[7].received <= now                  # a time ahead of the post is the post's


def test_an_older_read_never_overwrites_a_fresher_price(client):
    """Two posts for the same team and N: the one read later stands, whichever
    arrives last (the Hub sends oldest first, but a drop file held back and
    sent late must not take a fresher price's place)."""
    now = datetime.now(timezone.utc)
    fresh, old = now - timedelta(seconds=30), now - timedelta(seconds=500)
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.30, fresh_at=_iso(fresh))]})
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.40, fresh_at=_iso(old))]})
    (held,) = sot.PADDY_STORE.values()
    assert held.price == 1.30 and abs((held.received - fresh).total_seconds()) < 1
    # a newer read replaces it, and a row with no fresh_at is read at its post
    client.post("/paddy/most-prices", headers=H, json={"prices": [_team_sot(price=1.25)]})
    (held,) = sot.PADDY_STORE.values()
    assert held.price == 1.25


def test_in_one_post_the_newer_read_of_a_line_stands():
    now = datetime.now(timezone.utc)
    a = _paddy(n=5, price=1.2)
    b = _paddy(n=5, price=1.3)
    a.made, b.made = now - timedelta(seconds=10), now - timedelta(seconds=400)
    sot.store_paddy([a, b], now)
    (held,) = sot.PADDY_STORE.values()
    assert held.price == 1.2


def test_after_a_scraper_clock_step_back_a_new_read_takes_a_stale_held_price(client):
    """The Scraper's clock stepped back: each new read looks older than the
    held one. Once the held price is past PADDY_MAX_AGE_S by Render's own
    clock it no longer holds the line, and the new read is stored."""
    now = datetime.now(timezone.utc)
    held_at = now - timedelta(seconds=saves.PADDY_MAX_AGE_S + 10)
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.30, fresh_at=_iso(held_at))]})
    stepped = held_at - timedelta(seconds=60)
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.40, fresh_at=_iso(stepped))]})
    (held,) = sot.PADDY_STORE.values()
    assert held.price == 1.40
    # while the held price is fresh, an older read still never replaces it
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.25, fresh_at=_iso(now - timedelta(seconds=5)))]})
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_team_sot(price=1.50, fresh_at=_iso(now - timedelta(seconds=300)))]})
    (held,) = sot.PADDY_STORE.values()
    assert held.price == 1.25
