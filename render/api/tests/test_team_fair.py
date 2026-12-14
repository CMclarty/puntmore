"""POST /api/paddy/team-fair (14 Dec 2026): Bookie Bashing's fairs for team
fouls and team shots on target in one post, from the Scraper's `bb_team_stats`
job, each row routed by its `market` to the fouls or SOT store by that
market's own route's rules. /fouls-fair and /sot-fair keep working."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import fouls, saves, sot
from app.config import settings
from app.routers import saves_ingest

KO = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)
H = {"X-API-Key": "k-123"}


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


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "k-123")
    app = FastAPI()
    app.include_router(saves_ingest.router, prefix="/paddy")
    return TestClient(app)


def _row(**extra):
    """The row bb_team_stats writes (scraper/parsers/bb_team_stats.py)."""
    row = {"market": "fouls", "home": "Hull", "away": "Tottenham", "kickoff": "2026-12-14T20:00:00Z",
           "team": "Tottenham", "side": "away", "line": 9.5, "over": 1.43, "fresh_at": "2026-12-14T13:50:00Z"}
    row.update(extra)
    return row


def test_the_route_needs_the_ingest_key(client):
    assert client.post("/paddy/team-fair", json={"prices": []}).status_code == 401
    assert client.post("/paddy/team-fair", json={"prices": []}, headers=H).status_code == 200


def test_each_row_goes_to_its_markets_store(client):
    r = client.post("/paddy/team-fair", headers=H, json={"prices": [
        _row(), _row(line=12.5, over=2.84), _row(side="home", team="Hull", line=12.5, over=2.77),
        _row(market="sot", side="home", team="Hull", line=3.5, over=1.95),
        _row(market="sot", line=4.5, over=1.86)]})
    assert r.json() == {"stored": 5, "rejected": []}
    assert len(fouls.STORE) == 3 and len(sot.STORE) == 2 and len(saves.STORE) == 0
    away = fouls.fair_for_team("Hull", "Tottenham", KO, "away")
    assert {line: e.over for line, e in away.items()} == {9.5: 1.43, 12.5: 2.84}
    assert away[9.5].team == "Tottenham"
    assert {line: e.over for line, e in sot.fair_for_team("Hull", "Tottenham", KO, "home").items()} == {3.5: 1.95}
    assert {line: e.over for line, e in sot.fair_for_team("Hull", "Tottenham", KO, "away").items()} == {4.5: 1.86}
    made = datetime(2026, 12, 14, 13, 50, tzinfo=timezone.utc)
    assert all(e.made == made for e in [*fouls.STORE.values(), *sot.STORE.values()])


def test_a_bad_row_is_refused_alone(client):
    no_side = {k: v for k, v in _row().items() if k not in ("side", "team")}
    bad = [_row(market="saves"), {k: v for k, v in _row().items() if k != "market"}, "not a row",
           _row(market=["fouls"]),
           _row(over=1.0), _row(over=1000.5), _row(line=0), _row(side="draw"), no_side,
           _row(team="Hull"), _row(kickoff="not a time"), _row(fresh_at="yesterday"),
           _row(market="sot", over=1.8, under=1.8)]
    r = client.post("/paddy/team-fair", headers=H, json={"prices": [_row(), *bad, _row(market="sot")]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["stored"] == 2
    reasons = [x["reason"] for x in out["rejected"]]
    assert reasons[:4] == ["unknown market saves", "unknown market None", "not a row", "unknown market ['fouls']"]
    reasons = reasons[1:]
    assert [x.split(":")[:2] for x in reasons[3:7]] == [["fouls", " over"], ["fouls", " over"],
                                                       ["fouls", " line"], ["fouls", " side"]]
    assert reasons[7:] == [
        "fouls: no side: a team's line is needed", "fouls: team Hull is not the away side",
        "fouls: kickoff unreadable", "fouls: fresh_at unreadable",
        "sot: no fair price, or over/under not a fair pair"]
    assert len(fouls.STORE) == 1 and len(sot.STORE) == 1


def test_a_list_over_the_cap_is_a_422(client):
    rows = [_row()] * (saves_ingest.MAX_BATCH_ROWS + 1)
    assert client.post("/paddy/team-fair", headers=H, json={"prices": rows}).status_code == 422
    assert client.post("/paddy/team-fair", headers=H, json={"rows": []}).status_code == 422


def test_the_fouls_and_sot_routes_still_work_beside_it(client):
    plain = {k: v for k, v in _row().items() if k != "market"}
    assert client.post("/paddy/fouls-fair", headers=H, json={"prices": [plain]}).json()["stored"] == 1
    assert client.post("/paddy/sot-fair", headers=H, json={"prices": [plain]}).json()["stored"] == 1
    assert len(fouls.STORE) == 1 and len(sot.STORE) == 1


def _event():
    return {"id": "fx1", "home_team": "Hull City", "away_team": "Tottenham Hotspur",
            "commence_time": "2026-12-14T20:00:00Z", "sport_key": "soccer_epl",
            "bookmakers": [{"key": "paddypower", "markets": []}]}


def test_fouls_and_sot_rows_reach_the_feed_once_paired(client):
    """Paddy's rows (the sweep, /most-prices) and the fairs from /team-fair,
    the fixture named as OddsPapi names it: both markets on the feed."""
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event()]

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    paddy = [{"home": "Hull", "away": "Tottenham", "kickoff": "2026-12-14T20:00:00.000Z", "market": m,
              "side": side, "team": team, "n": n, "price": price}
             for m, side, team, n, price in (("team_fouls", "away", "Tottenham", 10, 1.8),
                                             ("team_sot", "home", "Hull", 4, 2.4))]
    assert client.post("/paddy/most-prices", headers=H, json={"prices": paddy}).json()["stored"] == 2
    assert client.post("/paddy/team-fair", headers=H, json={"prices": [
        _row(fresh_at=now), _row(market="sot", side="home", team="Hull", line=3.5, over=1.95,
                                 fresh_at=now)]}).json()["stored"] == 2
    item = next(i for i in build_feed(_Client(), 0.0) if i.event_id == "fx1")
    got = {(b.market, b.pick, b.odds, b.fair, b.line) for b in item.bets}
    assert ("fouls", "Tottenham Hotspur 10+ fouls", 1.8, 1.43, 9.5) in got
    assert ("sot", "Hull City 4+ shots on target", 2.4, 1.95, 3.5) in got


def test_a_fair_from_team_fair_is_aged_from_its_fresh_at(client):
    made = datetime.now(timezone.utc) - timedelta(seconds=saves.FAIR_MAX_AGE_S + 60)
    client.post("/paddy/team-fair", headers=H, json={"prices": [
        _row(fresh_at=made.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    (entry,) = fouls.STORE.values()
    assert abs((entry.received - made).total_seconds()) < 1
    assert fouls.fouls_value([_event()], 0.0, prices=[fouls.PaddyTeam(
        "Hull", "Tottenham", KO, "away", "Tottenham", 10, 1.8, received=datetime.now(timezone.utc))]) == []
