"""WOPs ("What Odds Paddy", Paddy's prebuilt bet builders; the register, 12 Dec
2026, Callum: "I like that approach"): the saves', fouls' and shots on target's
path. This slice holds Paddy's side only: the Paddy sweep's parser posts each
team's three WOPs to /paddy/most-prices (`market: "wop"`), held in memory
(cards/wop.py) and reported in /paddy/diagnostics' `wop`. No fair, no feed row."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cards import fouls, saves, sot, wop
from app.config import settings
from app.routers import saves_ingest


def _clear():
    for m in (wop, sot, fouls, saves):
        m.PADDY_STORE.clear()
        m.LAST_RUN.clear()
    wop.FAIR_STORE.clear()
    wop.PADDY_STORE.evicted = 0


@pytest.fixture(autouse=True)
def _empty_stores():
    _clear()
    yield
    _clear()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "k-123")
    app = FastAPI()
    app.include_router(saves_ingest.router, prefix="/paddy")
    return TestClient(app)


H = {"X-API-Key": "k-123"}


def _wop(**over):
    """A row as pp_most writes it (Liverpool v Leeds, 11 Dec 2026's prices)."""
    row = {"home": "Liverpool", "away": "Leeds", "kickoff": "2026-12-12T15:00:00.000Z",
           "market": "wop", "side": "home", "team": "Liverpool", "wop": "1g5c2k", "price": 2.25}
    row.update(over)
    return row


def _keeper(**over):
    row = {"home": "Liverpool", "away": "Leeds", "kickoff": "2026-12-12T15:00:00.000Z",
           "market": "keeper_saves", "side": "away", "team": "Leeds", "n": 4, "price": 1.5714}
    row.update(over)
    return row


SIX = [_wop(side="home", team="Liverpool", wop="1g5c", price=1.5714),
       _wop(side="home", team="Liverpool", wop="2g6c", price=3.25),
       _wop(side="home", team="Liverpool", wop="1g5c2k", price=2.25),
       _wop(side="away", team="Leeds", wop="1g5c", price=3.75),
       _wop(side="away", team="Leeds", wop="2g6c", price=13.0),
       _wop(side="away", team="Leeds", wop="1g5c2k", price=6.0)]


def test_paddys_wop_rows_ride_in_the_most_posts_and_are_held_per_team_and_wop(client):
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_keeper(), *SIX]})
    assert r.json() == {"stored": 7, "rejected": []}
    held = sorted((p.side, p.team, p.wop, p.price) for p in wop.PADDY_STORE.values())
    assert held == sorted((x["side"], x["team"], x["wop"], x["price"]) for x in SIX)
    (entry,) = [p for p in wop.PADDY_STORE.values() if (p.side, p.wop) == ("away", "2g6c")]
    assert (entry.home, entry.away, entry.kickoff) == (
        "Liverpool", "Leeds", datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc))
    assert [(p.n, p.price) for p in saves.PADDY_STORE.values()] == [(4, 1.5714)]
    assert len(fouls.PADDY_STORE) == len(sot.PADDY_STORE) == 0


def test_a_wop_resent_replaces_the_one_held():
    """Keyed on the event, the side and the WOP (slice 2 pairs on the same key)."""
    now = datetime.now(timezone.utc)
    ko = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
    wop.store_paddy([wop.PaddyWop("Liverpool", "Leeds", ko, "home", "Liverpool", "1g5c", 1.5714)],
                    now=now - timedelta(minutes=5))
    wop.store_paddy([wop.PaddyWop("Liverpool", "Leeds", ko, "home", "Liverpool", "1g5c", 1.6)], now=now)
    (entry,) = wop.PADDY_STORE.values()
    assert (entry.price, entry.received) == (1.6, now)
    assert wop.key(entry) == ("liverpool", "leeds", ko.date(), "home", "1g5c")


def test_a_bad_wop_row_is_named_and_never_costs_the_good_rows(client):
    bad = [_wop(wop="3g7c"), _wop(side="draw"), _wop(price=1.0), _wop(price=1001),
           _wop(kickoff="not a time"), _wop(team="Leeds"), _wop(wop=None)]
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_keeper(), *bad, _wop()]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["stored"] == 2
    reasons = [x["reason"] for x in out["rejected"]]
    assert [x.split(":")[:2] for x in reasons[:4]] == [
        ["wop", " wop"], ["wop", " side"], ["wop", " price"], ["wop", " price"]]
    assert reasons[4] == "wop: wop: Input should be '1g5c', '2g6c' or '1g5c2k'"
    assert reasons[5:] == ["kickoff unreadable", "wop: team Leeds is not the home side"]
    assert len(wop.PADDY_STORE) == 1 and len(saves.PADDY_STORE) == 1


def test_a_most_row_still_fails_the_post_beside_wop_rows(client):
    bad_most = {"home": "Liverpool", "away": "Leeds", "kickoff": "2026-12-12T15:00:00Z",
                "market": "most_corners", "home_price": 1.0, "tie_price": 9.0, "away_price": 2.0}
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_wop(), bad_most]})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][:2] == ["body", "prices"] and r.json()["detail"][0]["loc"][2] == 1
    assert len(wop.PADDY_STORE) == 0


def test_the_diagnostics_carry_a_wop_section():
    from app.cards.feed import diagnose

    class _Client:
        last_sweep = {}
        book = "paddypower"

    now = datetime.now(timezone.utc)
    ko = now + timedelta(hours=3)
    fresh = [wop.PaddyWop("Liverpool", "Leeds", ko, side, team, w, 2.0)
             for side, team in (("home", "Liverpool"), ("away", "Leeds")) for w in wop.WOPS]
    wop.store_paddy(fresh, now=now - timedelta(minutes=2))
    wop.store_paddy([wop.PaddyWop("Arsenal", "Bournemouth", ko, "home", "Arsenal", "1g5c", 1.5714)],
                    now=now - timedelta(seconds=saves.PADDY_MAX_AGE_S + 60))
    got = diagnose(_Client())["wop"]
    assert (got["paddy_prices_held"], got["stale_paddy"], got["fairs_held"], got["rows"],
            got["value_rows"]) == (7, 1, 0, 0, 0)
    assert got["paddy_age_s"]["newest"] == 120 and got["paddy_age_s"]["oldest"] == saves.PADDY_MAX_AGE_S + 60
    assert got["paddy_max_age_s"] == saves.PADDY_MAX_AGE_S == wop.PADDY_MAX_AGE_S
    assert got["wops"] == ["1g5c", "2g6c", "1g5c2k"]


def test_the_wop_section_says_nothing_is_held_before_a_post():
    got = wop.status()
    assert (got["paddy_prices_held"], got["paddy_age_s"], got["stale_paddy"], got["fairs_held"],
            got["rows"], got["value_rows"]) == (0, None, 0, 0, 0, 0)


def test_the_wop_stores_are_bounded():
    """ttl_cache.py's rule: a hard ceiling, evictions counted."""
    from app.ttl_cache import TTLCache
    assert isinstance(wop.PADDY_STORE, TTLCache) and isinstance(wop.FAIR_STORE, TTLCache)
    assert (wop.PADDY_STORE._maxsize, wop.PADDY_STORE._ttl) == (wop.PADDY_MAXSIZE, saves.PADDY_TTL)
    ko = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
    wop.store_paddy([wop.PaddyWop(f"H{i}", "A", ko, "home", f"H{i}", "1g5c", 2.0)
                     for i in range(wop.PADDY_MAXSIZE + 3)])
    assert len(wop.PADDY_STORE) == wop.PADDY_MAXSIZE and wop.status()["evicted"]["paddy"] == 3


def test_a_wop_price_is_aged_from_when_it_was_read(client):
    """14 Dec 2026: a row's `fresh_at` (when the Scraper read the price) is
    its age, as for the saves, fouls and SOT prices."""
    read = datetime.now(timezone.utc) - timedelta(seconds=300)
    r = client.post("/paddy/most-prices", headers=H,
                    json={"prices": [_wop(fresh_at=read.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    assert r.json()["stored"] == 1
    (held,) = wop.PADDY_STORE.values()
    assert abs((held.received - read).total_seconds()) < 1
    r = client.post("/paddy/most-prices", headers=H, json={"prices": [_wop(fresh_at="soon")]})
    assert [x["reason"] for x in r.json()["rejected"]] == ["wop: fresh_at unreadable"]


def test_an_older_wop_read_never_overwrites_a_fresher_price(client):
    fresh = datetime.now(timezone.utc) - timedelta(seconds=20)
    old = fresh - timedelta(seconds=400)
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_wop(price=3.0, fresh_at=fresh.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    client.post("/paddy/most-prices", headers=H,
                json={"prices": [_wop(price=3.5, fresh_at=old.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    (held,) = wop.PADDY_STORE.values()
    assert held.price == 3.0


def test_a_stale_held_wop_price_gives_way_to_a_new_read_after_a_clock_step_back(client):
    now = datetime.now(timezone.utc)
    held_at = now - timedelta(seconds=saves.PADDY_MAX_AGE_S + 10)
    for price, at in ((3.0, held_at), (3.5, held_at - timedelta(seconds=60))):
        client.post("/paddy/most-prices", headers=H,
                    json={"prices": [_wop(price=price, fresh_at=at.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    (held,) = wop.PADDY_STORE.values()
    assert held.price == 3.5
