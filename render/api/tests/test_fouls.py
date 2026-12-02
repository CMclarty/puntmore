"""Team fouls (cards/fouls.py; Callum, 2 Dec 2026: "in addition to the saves
bets, same process but for team fouls"): Paddy Power's price for one team to
commit N or more fouls (the Paddy sweep, /paddy/most-prices, `team_fouls`)
against Bookie Bashing's fair for that team and N (/paddy/fouls-fair). The
saves' process in every respect (cards/saves.py), on stores of its own."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import fouls, saves
from app.config import settings
from app.routers import saves_ingest

KO = datetime(2026, 12, 2, 19, 30, tzinfo=timezone.utc)
T0 = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _empty_stores():
    for m in (fouls, saves):
        m.STORE.clear()
        m.PADDY_STORE.clear()
        m.LAST_RUN.clear()
    yield
    for m in (fouls, saves):
        m.STORE.clear()
        m.PADDY_STORE.clear()
        m.LAST_RUN.clear()


def _event(home="Liverpool", away="Sunderland", ko="2026-12-02T19:30:00Z", book="paddypower"):
    return {"id": "fx1", "home_team": home, "away_team": away, "commence_time": ko,
            "sport_key": "soccer_epl", "bookmakers": [{"key": book, "markets": []}]}


def _paddy(home="Liverpool", away="Sunderland", side="away", n=10, price=1.5, ko=KO, team=None,
           received=None):
    return fouls.PaddyTeam(home, away, ko, side, team or (home if side == "home" else away), n,
                           price, received=received or datetime.now(timezone.utc))


def _fair(home="Liverpool", away="Sunderland", side="away", line=9.5, over=1.25, ko=KO, received=None):
    return fouls.FairFouls(home, away, ko, side, line, over, 1 / (1 - 1 / over),
                           received=received or datetime.now(timezone.utc))


# --- the value: the saves' rules, on the fouls' own stores ------------------------

def test_a_paddy_fouls_price_is_valued_against_the_fair_for_that_team_at_n_minus_a_half():
    rows = fouls.fouls_value([_event()], 0.0, prices=[_paddy(n=10, price=1.5)],
                             fairs=[_fair(line=9.5, over=1.25)])
    assert len(rows) == 1
    r = rows[0]
    assert (r.event_id, r.market_key, r.side, r.line) == ("fx1", "team_fouls_away", "Over", 9.5)
    assert (r.paddy_odds, r.fair_odds, r.pinnacle_odds, r.pinnacle_margin) == (1.5, 1.25, 1.25, 0.0)
    assert r.edge == round(1.5 / 1.25 - 1, 4) and r.basis == "fouls"


def test_the_fair_is_the_same_teams_at_the_same_line():
    fairs = [_fair(side="home", line=9.5, over=1.2), _fair(side="away", line=10.5, over=1.2)]
    assert fouls.fouls_value([_event()], -1.0, prices=[_paddy(side="away", n=10)], fairs=fairs) == []
    rows = fouls.fouls_value([_event()], -1.0, prices=[_paddy(side="home", n=10)], fairs=fairs)
    assert [(r.market_key, r.line) for r in rows] == [("team_fouls_home", 9.5)]


def test_the_minimum_edge_odds_limits_and_misread_rule_are_the_saves():
    args = dict(fairs=[_fair(over=2.0)])
    assert fouls.fouls_value([_event()], 0.06, prices=[_paddy(price=2.1)], **args) == []
    assert len(fouls.fouls_value([_event()], 0.05, prices=[_paddy(price=2.1)], **args)) == 1
    # Paddy's price from 1.1 to 10 only; an edge above +100% is a misread
    rows = fouls.fouls_value([_event()], -1.0, record=True,
                             prices=[_paddy(n=10, price=1.05), _paddy(n=11, price=4.5),
                                     _paddy(n=12, price=4.0)],
                             fairs=[_fair(line=9.5, over=1.0001 + 0.05), _fair(line=10.5, over=2.0),
                                    _fair(line=11.5, over=2.0)])
    assert [r.paddy_odds for r in rows] == [4.0]
    assert (fouls.LAST_RUN["outside_odds_limits"], fouls.LAST_RUN["implausible"]) == (1, 1)


def test_freshness_is_the_saves():
    fair = _fair(received=T0)
    fresh = _paddy(received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S - 1))
    stale = _paddy(received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S + 1))
    assert len(fouls.fouls_value([_event()], 0.0, prices=[fresh], fairs=[fair], now=T0)) == 1
    assert fouls.fouls_value([_event()], 0.0, prices=[stale], fairs=[fair], now=T0) == []
    old_fair = _fair(received=T0 - timedelta(seconds=saves.FAIR_MAX_AGE_S + 1))
    assert fouls.fouls_value([_event()], 0.0, prices=[_paddy(received=T0)], fairs=[old_fair],
                             now=T0) == []


def test_a_derby_reversed_joins_nothing():
    event = _event(home="Manchester City", away="Manchester United")
    ok_p = _paddy(home="Manchester City", away="Manchester United", side="home", price=1.5)
    ok_f = _fair(home="Manchester City", away="Manchester United", side="home", over=1.25)
    rev_p = _paddy(home="Manchester United", away="Manchester City", side="away",
                   team="Manchester City", price=1.5)
    assert len(fouls.fouls_value([event], 0.0, prices=[ok_p], fairs=[ok_f])) == 1
    assert fouls.fouls_value([event], 0.0, prices=[rev_p], fairs=[ok_f]) == []


def test_saves_and_fouls_never_price_each_other():
    """A keeper's 10+ saves fair is not a team's 10+ fouls fair, nor the
    other way round: each market keeps its own two stores."""
    saves.store([saves.FairSaves("Liverpool", "Sunderland", KO, "away", 9.5, 1.25, 5.0)])
    saves.store_paddy([saves.PaddyKeeper("Liverpool", "Sunderland", KO, "away", "Sunderland", 10, 1.5)])
    assert fouls.fouls_value([_event()], -1.0) == []
    assert [r.market_key for r in saves.saves_value([_event()], -1.0)] == ["keeper_saves_away"]
    saves.STORE.clear()
    saves.PADDY_STORE.clear()
    fouls.store([_fair()])
    fouls.store_paddy([_paddy()])
    assert saves.saves_value([_event()], -1.0) == []
    assert [r.market_key for r in fouls.fouls_value([_event()], -1.0)] == ["team_fouls_away"]


def test_the_fouls_pass_is_recorded_apart_from_the_saves():
    fouls.store([_fair()])
    fouls.store_paddy([_paddy(), _paddy(home="Leeds", away="Fulham")])
    from app.cards.feed import price_events
    price_events([_event()], -0.5, sweep=True)
    assert (fouls.LAST_RUN["matched"], fouls.LAST_RUN["paired"], fouls.LAST_RUN["rows"]) == (1, 1, 1)
    assert fouls.LAST_RUN["unmatched"] == ["Leeds v Fulham"]
    assert (saves.LAST_RUN["paddy_prices"], saves.LAST_RUN["rows"]) == (0, 0)


# --- the feed, the board kept, the diagnostics -----------------------------------

def test_fouls_rows_reach_the_feed_with_the_team_in_the_pick():
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event()]

    fouls.store_paddy([_paddy(side="home", n=10, price=1.5)])
    fouls.store([_fair(side="home", line=9.5, over=1.25)])
    item = next(i for i in build_feed(_Client(), 0.0) if i.event_id == "fx1")
    bet = next(b for b in item.bets if b.market == "fouls")
    assert (bet.pick, bet.odds, bet.fair, bet.line, bet.side, bet.basis) == (
        "Liverpool 10+ fouls", 1.5, 1.25, 9.5, "Over", "fouls")
    assert not any(f.market == "fouls" for f in item.fairs)       # no fair-only fouls rows


def test_fouls_rows_are_paddys_only():
    from app.cards.feed import price_events
    fouls.store_paddy([_paddy()])
    fouls.store([_fair()])
    assert [r.market_key for r in price_events([_event()], 0.0)] == ["team_fouls_away"]
    assert price_events([_event(book="williamhill")], 0.0, book="williamhill") == []


def test_market_name_and_pick_for_both_sides():
    from app.cards.feed import describe, market_name
    for side, team in (("home", "Liverpool"), ("away", "Sunderland")):
        (r,) = fouls.fouls_value([_event()], -1.0, prices=[_paddy(side=side, n=16, price=4.0)],
                                 fairs=[_fair(side=side, line=15.5, over=3.5)])
        assert market_name(r.market_key) == "fouls"
        assert describe(r) == f"{team} 16+ fouls"


def test_the_board_kept_serves_a_fouls_line_back():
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
    (r,) = fouls.fouls_value([_event()], -1.0, prices=[_paddy(n=12, price=2.0)],
                             fairs=[_fair(line=11.5, over=1.8)])
    now = datetime(2026, 12, 2, 12, 0)
    assert history.record(db, [r], now) == 1
    (game,) = history.board_at(db, now + timedelta(minutes=5))
    (bet,) = game.bets
    assert (bet.pick, bet.market, bet.line, bet.odds, bet.fair, bet.basis) == (
        "Sunderland 12+ fouls", "fouls", 11.5, 2.0, 1.8, "fouls")


def test_the_diagnostics_carry_a_fouls_section_beside_the_saves():
    from app.cards.feed import diagnose

    class _Client:
        last_sweep = {}
        book = "paddypower"

    now = datetime.now(timezone.utc)
    fouls.store_paddy([_paddy()], now=now - timedelta(minutes=3))
    fouls.store([_fair(), _fair(line=10.5)], now=now - timedelta(minutes=30))
    fouls.fouls_value([_event()], 0.0, record=True, now=now)
    got = diagnose(_Client())
    assert set(got["fouls"]) == set(got["saves"])
    f = got["fouls"]
    assert (f["paddy_prices_held"], f["fairs_held"], f["matched"], f["paired"], f["rows"]) == (1, 2, 1, 1, 1)
    assert (f["paddy_max_age_s"], f["fair_max_age_s"]) == (saves.PADDY_MAX_AGE_S, saves.FAIR_MAX_AGE_S)
    assert got["saves"]["paddy_prices_held"] == 0


def test_a_sweep_alerts_one_fouls_bet_per_team(monkeypatch):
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

    fouls.store_paddy([_paddy(n=10, price=1.4, ko=soon), _paddy(n=11, price=1.8, ko=soon)])
    fouls.store([_fair(line=9.5, over=1.25, ko=soon), _fair(line=10.5, over=1.5, ko=soon)])
    notifier = _Notifier()
    sched.sweep_cards(_Client(), notifier)
    sched._cards_notified.clear()
    lines = [ln for ln in notifier.sent[0].splitlines() if "fouls" in ln]
    assert len(lines) == 1 and "Sunderland 11+ fouls" in lines[0]      # +20% beats +12%


# --- the ingest: /paddy/fouls-fair and Paddy's rows on /paddy/most-prices ---------

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "k-123")
    app = FastAPI()
    app.include_router(saves_ingest.router, prefix="/paddy")
    return TestClient(app)


H = {"X-API-Key": "k-123"}


def _row(**extra):
    return {"home": "Liverpool", "away": "Sunderland", "kickoff": "2026-12-02T19:30:00Z",
            "team": "Sunderland", "side": "away", "line": 9.5, "over": 1.25, **extra}


def test_the_fouls_fair_route_needs_the_ingest_key(client):
    assert client.post("/paddy/fouls-fair", json={"prices": []}).status_code == 401
    assert client.post("/paddy/fouls-fair", json={"prices": []}, headers=H).status_code == 200


def test_the_fouls_fair_route_stores_a_teams_lines_in_the_fouls_store(client):
    r = client.post("/paddy/fouls-fair", headers=H, json={"prices": [
        _row(), _row(line=10.5, over=1.6), _row(side="home", team="Liverpool", line=9.5, over=1.15)]})
    assert r.json() == {"stored": 3, "rejected": []}
    assert len(fouls.STORE) == 3 and len(saves.STORE) == 0
    away = fouls.fair_for_team("Liverpool", "Sunderland", KO, "away")
    assert {line: e.over for line, e in away.items()} == {9.5: 1.25, 10.5: 1.6}
    assert away[9.5].team == "Sunderland" and away[9.5].under == pytest.approx(1 / (1 - 1 / 1.25))


def test_the_fouls_fair_route_refuses_row_by_row_as_the_saves_route_does(client):
    no_side = {k: v for k, v in _row().items() if k not in ("side", "team")}
    r = client.post("/paddy/fouls-fair", headers=H, json={"prices": [
        _row(), no_side, _row(team="Liverpool"), _row(kickoff="not a time"),
        _row(line=10.5, fresh_at="yesterday"), _row(line=11.5, over=1.8, under=1.8)]})
    assert r.status_code == 200
    assert r.json()["stored"] == 1
    assert [x["reason"] for x in r.json()["rejected"]] == [
        "no side: a team's line is needed", "team Liverpool is not the away side",
        "kickoff unreadable", "fresh_at unreadable",
        "no fair price, or over/under not a fair pair"]


def test_a_fouls_fair_is_aged_from_fresh_at(client):
    now = datetime.now(timezone.utc)
    made = now - timedelta(seconds=saves.FAIR_MAX_AGE_S - 60)
    client.post("/paddy/fouls-fair", headers=H,
                json={"prices": [_row(fresh_at=made.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    (entry,) = fouls.STORE.values()
    assert abs((entry.received - made).total_seconds()) < 1
    later = now + timedelta(seconds=120)
    assert fouls.fouls_value([_event()], 0.0, now=later,
                             prices=[_paddy(n=10, price=1.5, received=later)]) == []
    client.post("/paddy/fouls-fair", headers=H, json={"prices": [_row()]})     # no fresh_at: the post
    (entry,) = fouls.STORE.values()
    assert entry.made is None and entry.received >= now


def _team_fouls(**over):
    row = {"home": "Liverpool", "away": "Sunderland", "kickoff": "2026-12-02T19:30:00.000Z",
           "market": "team_fouls", "side": "away", "team": "Sunderland", "n": 10, "price": 1.2857}
    row.update(over)
    return row


def _keeper(**over):
    row = {"home": "Liverpool", "away": "Sunderland", "kickoff": "2026-12-02T19:30:00.000Z",
           "market": "keeper_saves", "side": "away", "team": "Sunderland", "n": 4, "price": 1.5714}
    row.update(over)
    return row


def test_paddys_fouls_rows_ride_in_the_most_posts_beside_the_saves(client):
    """The Paddy sweep's parser posts its rows unchanged: the shape pp_most writes."""
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [
        _keeper(), _team_fouls(), _team_fouls(side="home", team="Liverpool", n=16, price=3.75)]})
    assert r.json() == {"stored": 3, "rejected": []}
    held = sorted((p.side, p.team, p.n, p.price) for p in fouls.PADDY_STORE.values())
    assert held == [("away", "Sunderland", 10, 1.2857), ("home", "Liverpool", 16, 3.75)]
    assert [(p.n, p.price) for p in saves.PADDY_STORE.values()] == [(4, 1.5714)]


def test_a_bad_fouls_row_is_named_and_never_costs_the_good_rows(client):
    bad = [_team_fouls(n=0), _team_fouls(n=31), _team_fouls(price=1.0), _team_fouls(side="draw"),
           _team_fouls(kickoff="not a time"), _team_fouls(team="Liverpool")]
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_keeper(), *bad, _team_fouls()]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["stored"] == 2
    reasons = [x["reason"] for x in out["rejected"]]
    assert [x.split(":")[:2] for x in reasons[:4]] == [
        ["fouls", " n"], ["fouls", " n"], ["fouls", " price"], ["fouls", " side"]]
    assert reasons[4:] == ["kickoff unreadable", "fouls: team Liverpool is not the away side"]
    assert len(fouls.PADDY_STORE) == 1 and len(saves.PADDY_STORE) == 1
