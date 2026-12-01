"""Paddy's "most corners / most cards" prices from the desktop scraper, joined
to the team split's fair three-way (cards/most.py, routers/saves_ingest.py)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.cards import most
from app.cards.most import PaddyMost, _paddy_for, most_fairs, most_value, store
from app.cards.oddspapi import TEAM_CORNERS_AWAY, TEAM_CORNERS_HOME
from app.config import settings
from app.main import app

KEY = "test-ingest-key"
PIN = {8.5: (1.44, 2.75), 9.5: (1.74, 2.10), 10.5: (2.20, 1.68), 11.5: (2.95, 1.42)}


def _iso(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _mk(key, lines):
    outcomes = []
    for line, (over, under) in sorted(lines.items()):
        outcomes.append({"name": "Over", "point": line, "price": over})
        outcomes.append({"name": "Under", "point": line, "price": under})
    return {"key": key, "outcomes": outcomes}


def _event():
    return {
        "id": "e1", "home_team": "Arsenal", "away_team": "Chelsea",
        "commence_time": _iso(3), "sport_key": "soccer_epl",
        "bookmakers": [
            {"key": "pinnacle", "markets": [_mk("alternate_totals_corners", PIN),
                                           _mk(TEAM_CORNERS_HOME, {5.5: (1.90, 1.95)}),
                                           _mk(TEAM_CORNERS_AWAY, {4.5: (1.90, 1.95)})]},
            {"key": "paddypower", "markets": []},
        ],
    }


@pytest.fixture(autouse=True)
def _clear_store():
    most.STORE.clear()
    yield
    most.STORE.clear()


def _quote(home="Arsenal", away="Chelsea", hours=3, market="most_corners", prices=(2.0, 7.0, 2.4)):
    return PaddyMost(home, away, datetime.now(timezone.utc) + timedelta(hours=hours), market, *prices)


def test_a_quote_is_matched_by_team_names_and_kickoff_day():
    event = _event()
    assert _paddy_for(event, [_quote()]).keys() == {"most_corners"}
    assert _paddy_for(event, [_quote(home="Arsenal FC")]).keys() == {"most_corners"}   # fuzzy
    assert _paddy_for(event, [_quote(home="Real Madrid")]) == {}
    assert _paddy_for(event, [_quote(hours=40)]) == {}                                # wrong day


def test_a_fixture_with_a_price_becomes_value_rows_measured_against_the_band():
    event = _event()
    fair = next(f for f in most_fairs([event]) if f.market_key == "most_corners")
    # Prices exactly at the point fair are NOT value: the edge is measured
    # against the band's far end, so they read below fair — as a line would.
    at_fair = _quote(prices=(fair.fair("home"), fair.fair("tie"), fair.fair("away")))
    rows = most_value([event], -0.5, entries=[at_fair])
    assert {r.side for r in rows} == {"Home", "Tie", "Away"}
    assert all(r.edge < 0 for r in rows) and all(r.basis == "hybrid" for r in rows)
    assert all(r.line == 0.0 and r.market_key == "most_corners" for r in rows)
    # The row shows the fair the edge was measured against, so Odds ÷ Fair − 1
    # on the page IS the value printed.
    assert next(r for r in rows if r.side == "Home").fair_odds == round(fair.fair_high("home"), 3)
    # A price 10% above the band's far end is +10% value, on that outcome only.
    generous = _quote(prices=(fair.fair_high("home") * 1.10, 7.0, 2.4))
    rows = most_value([event], 0.0, entries=[generous])
    assert [r.side for r in rows] == ["Home"] and rows[0].edge == pytest.approx(0.10, abs=0.01)
    # No quote, no row — the fair stays a fair-only row on the feed.
    assert most_value([event], -0.5, entries=[]) == []


def test_the_feed_carries_a_priced_three_way_as_bets_not_fairs():
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event()]

    before = next(i for i in build_feed(_Client(), -0.5) if i.event_id == "e1")
    assert {f.market for f in before.fairs} == {"most_corners"} and len(before.fairs) == 3
    assert not any(b.market == "most_corners" for b in before.bets)

    store([_quote()])
    after = next(i for i in build_feed(_Client(), -0.5) if i.event_id == "e1")
    picks = {b.pick for b in after.bets if b.market == "most_corners"}
    assert picks == {"Arsenal most corners", "Tie most corners", "Chelsea most corners"}
    assert not any(f.market == "most_corners" for f in after.fairs)


def test_the_ingest_endpoint_stores_what_it_can_read(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", KEY)
    client = TestClient(app)
    r = client.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": _iso(3), "market": "most_corners",
         "home_price": 2.0, "tie_price": 7.0, "away_price": 2.4},
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "not a time", "market": "most_cards",
         "home_price": 2.0, "tie_price": 7.0, "away_price": 2.4},
    ]})
    assert r.status_code == 200, r.text
    assert r.json()["stored"] == 1 and r.json()["rejected"][0]["reason"] == "kickoff unreadable"
    assert len(most.STORE.values()) == 1
    assert client.post("/paddy/most-prices", headers={"X-API-Key": "wrong"},
                       json={"prices": []}).status_code == 401
    bad = client.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        {"home": "A", "away": "B", "kickoff": _iso(3), "market": "most_goals",
         "home_price": 2.0, "tie_price": 7.0, "away_price": 2.4}]})
    assert bad.status_code == 422


# --- Paddy's goalkeeper saves prices ride in the same batches -----------------

def _keeper(**over):
    row = {"home": "Arsenal", "away": "Chelsea", "kickoff": _iso(3), "market": "keeper_saves",
           "side": "away", "team": "Chelsea", "n": 4, "price": 2.5}
    row.update(over)
    return row


def _most_row(**over):
    row = {"home": "Arsenal", "away": "Chelsea", "kickoff": _iso(3), "market": "most_corners",
           "home_price": 2.0, "tie_price": 7.0, "away_price": 2.4}
    row.update(over)
    return row


@pytest.fixture
def ingest(monkeypatch):
    from app.cards import saves
    monkeypatch.setattr(settings, "saves_ingest_key", KEY)
    saves.PADDY_STORE.clear()
    yield TestClient(app)
    saves.PADDY_STORE.clear()


def test_a_batch_mixing_most_rows_and_keeper_saves_rows_stores_both(ingest):
    from app.cards import saves
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _most_row(), _keeper(), _keeper(side="home", team="Arsenal", n=3, price=1.8)]})
    assert r.status_code == 200, r.text
    assert r.json() == {"stored": 3, "rejected": []}
    assert len(most.STORE.values()) == 1
    held = sorted((p.side, p.team, p.n, p.price) for p in saves.PADDY_STORE.values())
    assert held == [("away", "Chelsea", 4, 2.5), ("home", "Arsenal", 3, 1.8)]


def test_a_bad_keeper_row_is_named_and_never_costs_the_good_rows(ingest):
    from app.cards import saves
    bad = [_keeper(n=16), _keeper(n=0), _keeper(price=1.0), _keeper(price=1500),
           _keeper(n="four"), _keeper(side="draw"), _keeper(price=None),
           {k: v for k, v in _keeper().items() if k != "side"},
           _keeper(kickoff="not a time"), _keeper(team="Arsenal")]
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _most_row(), *bad, _keeper(n=10, price=126.0)]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["stored"] == 2
    reasons = [x["reason"] for x in out["rejected"]]
    assert len(reasons) == len(bad)
    assert all(x["match"] == "Arsenal v Chelsea" for x in out["rejected"])
    assert [x.split(":")[1].strip() for x in reasons[:8]] == [
        "n", "n", "price", "price", "n", "side", "price", "side"]
    assert reasons[8:] == ["kickoff unreadable", "saves: team Arsenal is not the away side"]
    assert len(most.STORE.values()) == 1
    assert [(p.n, p.price) for p in saves.PADDY_STORE.values()] == [(10, 126.0)]


def test_paddy_names_need_not_equal_the_fixtures(ingest):
    """Paddy's names ("Betis"), Bookie Bashing's and OddsPapi's ("Real Betis")
    are matched by similarity, never equality."""
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _keeper(home="Real Betis", away="Rayo Vallecano", side="home", team="Betis")]})
    assert r.json() == {"stored": 1, "rejected": []}


def test_a_keeper_whose_team_is_the_other_side_in_a_derby_is_rejected(ingest):
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _keeper(home="Manchester City", away="Manchester United", side="away",
                team="Manchester City")]})
    assert r.json() == {"stored": 0, "rejected": [
        {"match": "Manchester City v Manchester United",
         "reason": "saves: team Manchester City is not the away side"}]}


def test_an_unknown_market_is_rejected_on_its_own(ingest):
    no_market = {k: v for k, v in _keeper().items() if k != "market"}
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _most_row(), _keeper(), _keeper(market="keeper_goals"), no_market, "junk"]})
    assert r.status_code == 200, r.text
    assert r.json()["stored"] == 2
    assert [x["reason"] for x in r.json()["rejected"]] == [
        "unknown market keeper_goals", "unknown market None", "not a row"]


def test_a_bad_most_row_still_refuses_the_post(ingest):
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY},
                    json={"prices": [_most_row(), _keeper(), _most_row(home_price=150)]})
    assert r.status_code == 422
    assert len(most.STORE.values()) == 0


def test_a_mixed_batch_of_3000_rows_is_taken(ingest):
    from app.cards import saves
    rows = []
    for g in range(300):
        home, away = f"Home {g}", f"Away {g}"
        rows.append(_most_row(home=home, away=away))
        rows.append(_most_row(home=home, away=away, market="most_cards"))
        for side, team in (("home", home), ("away", away)):
            rows += [_keeper(home=home, away=away, side=side, team=team, n=n) for n in range(3, 7)]
    assert len(rows) == 3000
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": rows})
    assert r.status_code == 200, r.text
    assert r.json() == {"stored": 3000, "rejected": []}
    assert len(saves.PADDY_STORE) == 2400 and len(most.STORE.values()) == 600


def test_a_bad_most_row_is_named_by_its_index_in_the_post(ingest):
    r = ingest.post("/paddy/most-prices", headers={"X-API-Key": KEY}, json={"prices": [
        _keeper(market="keeper_goals"), _keeper(n=99), _most_row(), _most_row(home_price=150)]})
    assert r.status_code == 422
    locs = [e["loc"] for e in r.json()["detail"]]
    assert locs == [["body", "prices", 3, "most_corners", "home_price"]]   # 3, not 1
