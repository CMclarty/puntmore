"""Goalkeeper saves: Bookie Bashing's fair per goalkeeper, sent in by the
Scraper (scraper/parsers/bb_saves.py) — see cards/saves.py. saves_value still
reads an OddsPapi market until Paddy's own prices arrive from the Scraper."""
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import saves
from app.cards.oddspapi import SAVES
from app.config import settings
from app.routers import saves_ingest

KO = datetime(2026, 10, 18, 15, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _empty_store():
    saves.STORE.clear()
    yield
    saves.STORE.clear()


def _event(home="Arsenal", away="Chelsea", over=2.1, under=1.75, line=7.5, ko="2026-10-18T15:00:00Z"):
    return {
        "id": "fx1", "home_team": home, "away_team": away, "commence_time": ko,
        "sport_key": "soccer_epl",
        "bookmakers": [{"key": "paddypower", "markets": [{"key": SAVES, "outcomes": [
            {"name": "Over", "point": line, "price": over},
            {"name": "Under", "point": line, "price": under},
        ]}]}],
    }


def test_a_missing_side_is_the_complement_and_a_vigged_pair_is_refused():
    over, under = saves.complete(2.0, None)
    assert (over, round(under, 4)) == (2.0, 2.0)
    assert saves.complete(None, 1.25)[0] == pytest.approx(5.0)
    assert saves.complete(1.9, 1.9) is None          # 105% book: not fair
    assert saves.complete(None, None) is None


def test_paddy_is_valued_against_the_fair_price_on_the_matching_fixture():
    saves.store([saves.FairSaves("Arsenal FC", "Chelsea", KO, "home", 7.5, 1.9, 2.111)])
    rows = saves.saves_value([_event()], min_edge=0.0)
    assert [(r.side, r.line, r.edge) for r in rows] == [("Over", 7.5, round(2.1 / 1.9 - 1, 4))]
    assert rows[0].market_key == SAVES and rows[0].pinnacle_margin == 0.0


def test_a_fair_price_for_another_day_or_other_teams_is_not_joined():
    saves.store([
        saves.FairSaves("Arsenal", "Chelsea", datetime(2026, 10, 25, 15, tzinfo=timezone.utc), "home", 7.5, 1.5, 3.0),
        saves.FairSaves("Arsenal", "Everton", KO, "home", 7.5, 1.5, 3.0),
        saves.FairSaves("Arsenal U21", "Chelsea U21", KO, "home", 7.5, 1.5, 3.0),
    ])
    assert saves.saves_value([_event()], min_edge=-1.0) == []


def test_a_line_paddy_does_not_quote_gives_no_row():
    saves.store([saves.FairSaves("Arsenal", "Chelsea", KO, "home", 8.5, 1.5, 3.0)])
    assert saves.saves_value([_event(line=7.5)], min_edge=-1.0) == []


def test_saves_rows_reach_every_consumer_through_price_events():
    from app.routers.cards import price_events
    saves.store([saves.FairSaves("Arsenal", "Chelsea", KO, "home", 7.5, 1.9, 2.111)])
    rows = price_events([_event()], 0.0)
    assert [r.market_key for r in rows] == [SAVES]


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
