"""Goalkeeper saves: Bookie Bashing's fair per goalkeeper (scraper/parsers/
bb_saves.py, /paddy/saves-fair) against Paddy Power's own price per goalkeeper
(the Paddy sweep, /paddy/most-prices) — see cards/saves.py. OddsPapi has no
part in it."""
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import saves
from app.config import settings
from app.routers import saves_ingest

KO = datetime(2026, 10, 18, 15, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _empty_store():
    saves.STORE.clear()
    saves.PADDY_STORE.clear()
    saves.LAST_RUN.clear()
    yield
    saves.STORE.clear()
    saves.PADDY_STORE.clear()
    saves.LAST_RUN.clear()


def _event(home="Arsenal", away="Chelsea", ko="2026-10-18T15:00:00Z", book="paddypower"):
    """A sweep fixture. Paddy's keeper prices are not on it: they come from the
    Scraper (PADDY_STORE), never OddsPapi."""
    return {"id": "fx1", "home_team": home, "away_team": away, "commence_time": ko,
            "sport_key": "soccer_epl", "bookmakers": [{"key": book, "markets": []}]}


def _paddy(home="Arsenal", away="Chelsea", side="away", n=4, price=2.5, ko=KO, team=None):
    return saves.PaddyKeeper(home, away, ko, side, team or (home if side == "home" else away), n, price)


def _fair(home="Arsenal", away="Chelsea", side="away", line=3.5, over=2.0, ko=KO):
    return saves.FairSaves(home, away, ko, side, line, over, 1 / (1 - 1 / over))


def test_a_paddy_keeper_price_is_valued_against_bookie_bashings_fair_for_that_keeper():
    rows = saves.saves_value([_event()], min_edge=0.0,
                             prices=[_paddy(n=4, price=2.5)], fairs=[_fair(line=3.5, over=2.0)])
    assert len(rows) == 1
    r = rows[0]
    assert (r.event_id, r.market_key, r.side, r.line) == ("fx1", "keeper_saves_away", "Over", 3.5)
    assert (r.paddy_odds, r.fair_odds, r.pinnacle_odds) == (2.5, 2.0, 2.0)
    assert r.edge == round(2.5 / 2.0 - 1, 4) and r.pinnacle_margin == 0.0 and r.basis == "saves"


def test_the_minimum_edge_applies_as_on_every_other_market():
    args = dict(prices=[_paddy(price=2.1)], fairs=[_fair(over=2.0)])
    assert saves.saves_value([_event()], min_edge=0.06, **args) == []
    assert len(saves.saves_value([_event()], min_edge=0.05, **args)) == 1


def test_the_fair_is_the_same_keepers_at_line_n_minus_a_half():
    fairs = [_fair(side="home", line=3.5, over=1.5), _fair(side="away", line=4.5, over=1.5)]
    # Away keeper 4+ needs the AWAY fair at 3.5: the home keeper's 3.5 and the
    # away keeper's 4.5 are not it.
    assert saves.saves_value([_event()], -1.0, prices=[_paddy(side="away", n=4)], fairs=fairs) == []
    rows = saves.saves_value([_event()], -1.0, prices=[_paddy(side="home", n=4)], fairs=fairs)
    assert [(r.market_key, r.line) for r in rows] == [("keeper_saves_home", 3.5)]


def test_no_paddy_price_no_row_and_no_fair_no_row():
    assert saves.saves_value([_event()], -1.0, prices=[], fairs=[_fair()]) == []
    assert saves.saves_value([_event()], -1.0, prices=[_paddy()], fairs=[]) == []


def test_a_paddy_price_for_another_day_or_other_teams_is_not_joined():
    fairs = [_fair()]
    for quote in (_paddy(ko=datetime(2026, 10, 25, 15, tzinfo=timezone.utc)),
                  _paddy(away="Everton"),
                  _paddy(home="Arsenal U21", away="Chelsea U21")):
        assert saves.saves_value([_event()], -1.0, prices=[quote], fairs=fairs) == []


def test_names_are_matched_to_the_fixture_on_both_sides():
    """Paddy's names and Bookie Bashing's are each matched to the sweep's
    fixture, and the row carries the fixture's own names."""
    rows = saves.saves_value([_event(home="Arsenal", away="Chelsea")], -1.0,
                             prices=[_paddy(home="Arsenal FC", away="Chelsea")],
                             fairs=[_fair(home="Arsenal", away="Chelsea FC")])
    assert [(r.home_team, r.away_team) for r in rows] == [("Arsenal", "Chelsea")]


def test_an_oddspapi_saves_market_is_never_read():
    event = _event()
    event["bookmakers"][0]["markets"] = [{"key": "totals_saves", "outcomes": [
        {"name": "Over", "point": 3.5, "price": 9.0}, {"name": "Under", "point": 3.5, "price": 9.0}]}]
    assert saves.saves_value([event], -1.0, prices=[], fairs=[_fair()]) == []


def test_the_run_is_counted_for_diagnostics():
    saves.saves_value([_event()], 0.0,
                      prices=[_paddy(n=4, price=2.5), _paddy(n=5, price=1.1),
                              _paddy(n=6), _paddy(home="Leeds", away="Fulham")],
                      fairs=[_fair(line=3.5, over=2.0), _fair(line=4.5, over=3.0)])
    run = saves.LAST_RUN
    assert (run["paddy_prices"], run["fairs"], run["matched"], run["paired"], run["rows"]) == (4, 2, 3, 2, 1)
    assert run["unmatched"] == ["Leeds v Fulham"]


def test_saves_rows_reach_the_feed_with_the_keepers_team_in_the_pick():
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event(home="Brentford", away="Chelsea")]

    saves.store_paddy([_paddy(home="Brentford", side="home", n=4, price=2.5)])
    saves.store([_fair(home="Brentford", side="home", line=3.5, over=2.0)])
    item = next(i for i in build_feed(_Client(), 0.0) if i.event_id == "fx1")
    bet = next(b for b in item.bets if b.market == "saves")
    assert (bet.pick, bet.odds, bet.fair, bet.line, bet.side, bet.basis) == (
        "Brentford keeper 4+ saves", 2.5, 2.0, 3.5, "Over", "saves")
    assert not any(f.market == "saves" for f in item.fairs)    # no fair-only saves rows


def test_saves_rows_are_paddys_only():
    from app.cards.feed import price_events
    saves.store_paddy([_paddy()])
    saves.store([_fair()])
    assert [r.market_key for r in price_events([_event()], 0.0)] == ["keeper_saves_away"]
    assert price_events([_event(book="williamhill")], 0.0, book="williamhill") == []


def test_the_paddy_store_keeps_the_most_rows_freshness_and_size():
    from app.cards import most
    assert saves.PADDY_STORE._ttl == most.STORE._ttl
    assert saves.PADDY_STORE._maxsize == most.STORE._maxsize


def test_the_diagnostics_carry_a_saves_section_for_paddy():
    from app.cards.feed import diagnose

    class _Client:
        last_sweep = {}
        book = "paddypower"

    saves.store_paddy([_paddy()])
    saves.store([_fair(), _fair(line=4.5)])
    saves.saves_value([_event()], 0.0)
    got = diagnose(_Client())["saves"]
    assert (got["paddy_prices_held"], got["fairs_held"]) == (1, 2)
    assert (got["matched"], got["paired"], got["rows"]) == (1, 1, 1)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "k-123")
    app = FastAPI()
    app.include_router(saves_ingest.router, prefix="/paddy")
    return TestClient(app)


def test_the_ingest_endpoint_needs_its_key(client, monkeypatch):
    body = {"prices": []}
    assert client.post("/paddy/saves-fair", json=body).status_code == 401
    assert client.post("/paddy/saves-fair", json=body, headers={"X-API-Key": "nope"}).status_code == 401
    monkeypatch.setattr(settings, "saves_ingest_key", "")
    assert client.post("/paddy/saves-fair", json=body, headers={"X-API-Key": "k-123"}).status_code == 503


def test_the_ingest_endpoint_stores_good_rows_and_says_why_others_were_refused(client):
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Arsenal",
         "side": "home", "line": 2.5, "over": 1.9},
        {"home": "Leeds", "away": "Fulham", "kickoff": "not a time", "team": "Leeds", "side": "home",
         "line": 2.5, "over": 1.9},
        {"home": "Spurs", "away": "Villa", "kickoff": "2026-10-18T15:00:00", "team": "Villa", "side": "away",
         "line": 2.5, "over": 1.8, "under": 1.8},
    ]})
    assert r.status_code == 200
    out = r.json()
    assert out["stored"] == 1
    assert [x["reason"] for x in out["rejected"]] == [
        "kickoff unreadable", "no fair price, or over/under not a fair pair"]
    assert len(saves.STORE) == 1


def test_a_keepers_line_is_stored_per_side(client):
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Arsenal",
         "side": "home", "line": 2.5, "over": 1.9},
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Chelsea",
         "side": "away", "line": 2.5, "over": 1.6},
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Chelsea",
         "side": "away", "line": 3.5, "over": 2.4},
    ]})
    assert r.json() == {"stored": 3, "rejected": []}
    home = saves.fair_for_keeper("Arsenal", "Chelsea", KO, "home")
    away = saves.fair_for_keeper("Arsenal", "Chelsea", KO, "away")
    assert {line: e.over for line, e in home.items()} == {2.5: 1.9}
    assert {line: e.over for line, e in away.items()} == {2.5: 1.6, 3.5: 2.4}
    assert away[2.5].team == "Chelsea" and away[2.5].side == "away"
    assert away[2.5].under == pytest.approx(1 / (1 - 1 / 1.6))


def test_a_row_with_no_side_is_the_old_match_total_and_is_not_stored(client):
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "line": 7.5, "over": 1.9},
    ]})
    assert r.status_code == 200
    assert r.json() == {"stored": 0, "rejected": [
        {"match": "Arsenal v Chelsea", "line": 7.5, "reason": "match total: no longer used"}]}
    assert len(saves.STORE) == 0


def test_a_side_that_is_not_home_or_away_is_refused(client):
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "side": "draw",
         "line": 2.5, "over": 1.9}]})
    assert r.status_code == 422


def test_a_long_keepers_fair_is_taken(client):
    """12 or more saves by one keeper is a long price: Bookie Bashing's fair
    can run past 100, and one row refused by the schema fails the whole post."""
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Arsenal",
         "side": "home", "line": 11.5, "over": 750.0}]})
    assert r.json() == {"stored": 1, "rejected": []}


def test_fair_for_keeper_matches_names_and_day_like_the_fixture_join():
    saves.store([
        saves.FairSaves("Arsenal FC", "Chelsea", KO, "away", 2.5, 1.6, 2.667, team="Chelsea"),
        saves.FairSaves("Arsenal", "Chelsea", datetime(2026, 10, 25, 15, tzinfo=timezone.utc), "away",
                        3.5, 2.0, 2.0, team="Chelsea"),
        saves.FairSaves("Arsenal U21", "Chelsea U21", KO, "away", 4.5, 3.0, 1.5, team="Chelsea U21"),
        saves.FairSaves("Arsenal", "Chelsea", KO, "home", 5.5, 4.0, 1.333, team="Arsenal"),
    ])
    got = saves.fair_for_keeper("Arsenal", "Chelsea", "2026-10-18T16:00:00Z", "away")
    assert list(got) == [2.5]                       # another day, the U21s, the other keeper: not his
    assert saves.fair_for_keeper("Arsenal", "Everton", KO, "away") == {}
