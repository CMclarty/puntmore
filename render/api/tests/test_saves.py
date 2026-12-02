"""Goalkeeper saves: Bookie Bashing's fair per goalkeeper (scraper/parsers/
bb_saves.py, /paddy/saves-fair) against Paddy Power's own price per goalkeeper
(the Paddy sweep, /paddy/most-prices) — see cards/saves.py. OddsPapi has no
part in it."""
from datetime import datetime, timedelta, timezone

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


def _paddy(home="Arsenal", away="Chelsea", side="away", n=4, price=2.5, ko=KO, team=None,
           received=None):
    return saves.PaddyKeeper(home, away, ko, side, team or (home if side == "home" else away), n,
                             price, received=received or datetime.now(timezone.utc))


def _fair(home="Arsenal", away="Chelsea", side="away", line=3.5, over=2.0, ko=KO, received=None):
    return saves.FairSaves(home, away, ko, side, line, over, 1 / (1 - 1 / over),
                           received=received or datetime.now(timezone.utc))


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
    saves.saves_value([_event()], 0.0, record=True,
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


def test_the_diagnostics_carry_a_saves_section_for_paddy():
    from app.cards.feed import diagnose

    class _Client:
        last_sweep = {}
        book = "paddypower"

    now = datetime.now(timezone.utc)
    saves.store_paddy([_paddy()], now=now - timedelta(minutes=3))
    saves.store([_fair(), _fair(line=4.5)], now=now - timedelta(minutes=30))
    saves.store([_fair(line=5.5)], now=now - timedelta(hours=3))           # stale
    saves.saves_value([_event()], 0.0, record=True, now=now)
    got = diagnose(_Client())["saves"]
    assert (got["paddy_prices_held"], got["fairs_held"]) == (1, 3)
    assert (got["matched"], got["paired"], got["rows"]) == (1, 1, 1)
    assert (got["stale_paddy"], got["stale_fairs"], got["implausible"]) == (0, 1, 0)
    assert round(got["paddy_age_s"]["oldest"] / 60) == 3
    assert round(got["fairs_age_s"]["oldest"] / 3600) == 3
    assert round(got["fairs_age_s"]["newest"] / 60) == 30
    assert got["evicted"] == {"paddy": 0, "fairs": 0}


# --- freshness: a price not resent leaves the board --------------------------

T0 = datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc)


def test_a_paddy_price_older_than_its_limit_gives_no_row():
    fair = _fair(over=2.0, received=T0)
    fresh = _paddy(price=2.5, received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S - 1))
    stale = _paddy(price=2.5, received=T0 - timedelta(seconds=saves.PADDY_MAX_AGE_S + 1))
    assert len(saves.saves_value([_event()], 0.0, prices=[fresh], fairs=[fair], now=T0)) == 1
    assert saves.saves_value([_event()], 0.0, prices=[stale], fairs=[fair], now=T0) == []
    assert saves.PADDY_MAX_AGE_S == 15 * 60


def test_a_fair_older_than_its_limit_gives_no_row():
    quote = _paddy(price=2.5, received=T0)
    stale = _fair(over=2.0, received=T0 - timedelta(seconds=saves.FAIR_MAX_AGE_S + 1))
    assert saves.saves_value([_event()], 0.0, prices=[quote], fairs=[stale], now=T0) == []
    assert saves.FAIR_MAX_AGE_S == 2 * 3600


def test_a_price_not_resent_drops_off_the_board_and_a_resent_one_stays():
    saves.store([_fair(over=2.0)], now=T0)
    saves.store_paddy([_paddy(price=2.5)], now=T0)
    assert len(saves.saves_value([_event()], 0.0, now=T0 + timedelta(minutes=5))) == 1
    assert saves.saves_value([_event()], 0.0, now=T0 + timedelta(minutes=16)) == []
    saves.store_paddy([_paddy(price=2.5)], now=T0 + timedelta(minutes=10))    # resent
    assert len(saves.saves_value([_event()], 0.0, now=T0 + timedelta(minutes=20))) == 1


def test_stale_entries_are_counted_on_the_sweeps_pass():
    saves.saves_value([_event()], 0.0, now=T0, record=True,
                      prices=[_paddy(received=T0 - timedelta(hours=1)), _paddy(n=5, received=T0)],
                      fairs=[_fair(received=T0 - timedelta(hours=3))])
    assert (saves.LAST_RUN["stale_paddy"], saves.LAST_RUN["stale_fairs"]) == (1, 1)


# --- a derby the wrong way round, and a kick-off that cannot be read ---------

def test_a_derby_reversed_by_either_source_joins_nothing():
    city_v_united = _event(home="Manchester City", away="Manchester United")
    straight_p = _paddy(home="Manchester City", away="Manchester United", side="home", price=2.5)
    straight_f = _fair(home="Manchester City", away="Manchester United", side="home", over=2.0)
    reversed_p = _paddy(home="Manchester United", away="Manchester City", side="away",
                        team="Manchester City", price=2.5)
    reversed_f = _fair(home="Manchester United", away="Manchester City", side="away", over=2.0)
    assert len(saves.saves_value([city_v_united], 0.0, prices=[straight_p], fairs=[straight_f])) == 1
    assert saves.saves_value([city_v_united], 0.0, prices=[reversed_p], fairs=[straight_f]) == []
    assert saves.saves_value([city_v_united], 0.0, prices=[straight_p], fairs=[reversed_f]) == []


@pytest.mark.parametrize("home, away", [
    ("Manchester City", "Manchester United"),
    ("Man City", "Man Utd"),
    ("Sheffield United", "Sheffield Wednesday"),
])
def test_a_derby_stored_the_wrong_way_round_on_an_agreeing_side_joins_nothing(home, away):
    """Only the orientation is wrong: stored as away v home, side "home" and
    the team that IS that entry's home side, so every other check passes.
    Joined straight, the away keeper's prices would price the home keeper."""
    event = _event(home=home, away=away)
    rev_p = _paddy(home=away, away=home, side="home", team=away, price=2.5)
    rev_f = _fair(home=away, away=home, side="home", over=2.0)
    ok_p = _paddy(home=home, away=away, side="home", team=home, price=2.5)
    ok_f = _fair(home=home, away=away, side="home", over=2.0)
    assert saves.saves_value([event], 0.0, prices=[rev_p], fairs=[ok_f]) == []
    assert saves.saves_value([event], 0.0, prices=[ok_p], fairs=[rev_f]) == []
    assert saves.saves_value([event], 0.0, prices=[rev_p], fairs=[rev_f]) == []
    assert saves.fair_for_keeper(home, away, KO, "home", [rev_f]) == {}
    # The straight pair still prices: the check refuses the reverse only.
    if saves.team_similarity(home, away) >= saves.MIN_TEAM_SIMILARITY:
        assert saves.fair_for_keeper(home, away, KO, "home", [ok_f])
    assert len(saves.saves_value([event], 0.0, prices=[ok_p], fairs=[ok_f])) == 1


def test_an_unreadable_kickoff_joins_nothing():
    assert saves.fair_for_keeper("Arsenal", "Chelsea", "not a time", "away", [_fair()]) == {}
    assert saves.saves_value([_event(ko="")], -1.0, prices=[_paddy()], fairs=[_fair()]) == []


# --- ties: the newest received wins -----------------------------------------

def test_a_kickoff_moved_across_midnight_prices_off_the_newest_post():
    before = datetime(2026, 10, 18, 23, 30, tzinfo=timezone.utc)
    after = datetime(2026, 10, 19, 0, 30, tzinfo=timezone.utc)
    event = _event(ko="2026-10-19T00:00:00Z")      # equally near both
    saves.store_paddy([_paddy(ko=before, price=2.2)], now=T0)
    saves.store_paddy([_paddy(ko=after, price=2.6)], now=T0 + timedelta(minutes=1))
    saves.store([_fair(ko=before, over=2.1)], now=T0)
    saves.store([_fair(ko=after, over=2.0)], now=T0 + timedelta(minutes=1))
    assert len(saves.PADDY_STORE) == 2 and len(saves.STORE) == 2       # two days, two keys
    rows = saves.saves_value([event], 0.0, now=T0 + timedelta(minutes=2))
    assert [(r.paddy_odds, r.fair_odds) for r in rows] == [(2.6, 2.0)]


# --- misreads, and what the sweep alone records -------------------------------

def test_an_edge_over_100_percent_is_a_misread_never_a_row():
    rows = saves.saves_value([_event()], 0.0, record=True,
                             prices=[_paddy(n=4, price=4.5), _paddy(n=5, price=4.0)],
                             fairs=[_fair(line=3.5, over=2.0), _fair(line=4.5, over=2.0)])
    assert [r.paddy_odds for r in rows] == [4.0]            # +100% exactly is allowed
    assert saves.LAST_RUN["implausible"] == 1


def test_only_the_sweeps_pass_records_the_run():
    from app.routers.cards import build_feed

    class _Client:
        def get_events(self):
            return [_event()]

    saves.store_paddy([_paddy()])
    saves.store([_fair()])
    saves.saves_value([_event()], 0.0)
    build_feed(_Client(), 0.0)
    assert saves.LAST_RUN == {}
    from app.cards.feed import price_events
    price_events([_event()], -0.5, sweep=True)
    assert saves.LAST_RUN["rows"] == 1


def test_a_sweep_alerts_one_saves_bet_per_keeper_and_never_a_misread(monkeypatch):
    from app import scheduler as sched
    monkeypatch.setattr(settings, "cards_discord_alerts", True)
    sched._cards_notified.clear()

    class _Client:
        def get_events(self):
            return [_event(ko=(datetime.now(timezone.utc) + timedelta(hours=2)).isoformat())]

    class _Notifier:
        def __init__(self):
            self.sent = []

        def send(self, message):
            self.sent.append(message)

    soon = datetime.now(timezone.utc) + timedelta(hours=2)
    saves.store_paddy([_paddy(n=4, price=2.4, ko=soon), _paddy(n=5, price=3.3, ko=soon),
                       _paddy(side="home", team="Arsenal", n=4, price=9.0, ko=soon)])
    saves.store([_fair(line=3.5, over=2.0, ko=soon), _fair(line=4.5, over=3.0, ko=soon),
                 _fair(side="home", line=3.5, over=2.0, ko=soon)])
    notifier = _Notifier()
    sched.sweep_cards(_Client(), notifier)
    sched._cards_notified.clear()
    assert len(notifier.sent) == 1
    lines = [ln for ln in notifier.sent[0].splitlines() if "saves" in ln]
    assert len(lines) == 1 and "Chelsea keeper 4+ saves" in lines[0]    # +20% beats +10%


def test_both_stores_hold_72_hours_of_games_and_count_evictions():
    assert saves.STORE._maxsize == saves.PADDY_STORE._maxsize == 20000
    from app.ttl_cache import TTLCache
    c = TTLCache(ttl=60, maxsize=2)
    for k in range(5):
        c.set(k, k)
    assert c.evicted == 3
    c.set_many((k, k) for k in range(5, 8))         # one sweep, same ceiling
    assert c.evicted == 6 and c.values() == [6, 7]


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


def test_a_fair_whose_team_contradicts_its_side_is_rejected_on_its_own(client):
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Chelsea",
         "side": "home", "line": 2.5, "over": 1.9},
        {"home": "Manchester City", "away": "Manchester United", "kickoff": "2026-10-18T15:00:00Z",
         "team": "Manchester City", "side": "away", "line": 2.5, "over": 1.9},
        {"home": "Real Betis", "away": "Rayo Vallecano", "kickoff": "2026-10-18T15:00:00Z",
         "team": "Betis", "side": "home", "line": 2.5, "over": 1.9},
    ]})
    assert r.status_code == 200
    assert r.json()["stored"] == 1
    assert [x["reason"] for x in r.json()["rejected"]] == [
        "team Chelsea is not the home side", "team Manchester City is not the away side"]


# --- Callum, 1 Dec 2026: Paddy's price between 1.1 and 10 -------------------

@pytest.mark.parametrize("price, shown", [(1.09, False), (1.1, True), (10.0, True), (10.01, False)])
def test_a_saves_row_is_shown_only_for_paddy_prices_from_1_1_to_10(price, shown):
    fair = _fair(over=5.0)       # 10.0 is +100% against it, never a misread
    rows = saves.saves_value([_event()], -1.0, record=True,
                             prices=[_paddy(price=price)], fairs=[fair])
    assert bool(rows) == shown
    assert saves.LAST_RUN["outside_odds_limits"] == (0 if shown else 1)
    assert (saves.MIN_PADDY_ODDS, saves.MAX_PADDY_ODDS) == (1.1, 10.0)


def test_a_price_outside_the_limits_is_still_stored(client):
    r = client.post("/paddy/most-prices", headers={"X-API-Key": "k-123"}, json={"prices": [
        {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z",
         "market": "keeper_saves", "side": "away", "team": "Chelsea", "n": 10, "price": 126.0}]})
    assert r.json() == {"stored": 1, "rejected": []}
    assert [p.price for p in saves.PADDY_STORE.values()] == [126.0]


# --- the stores under load ----------------------------------------------------

def test_a_reader_while_a_writer_stores_3000_entries_never_raises():
    import threading
    entries = [_fair(home=f"Home {i}", away=f"Away {i}", line=3.5) for i in range(3000)]
    errors, done = [], threading.Event()

    def read():
        while not done.is_set():
            try:
                saves.STORE.values()
                saves.STORE.dump()
                saves.status()
            except Exception as exc:          # noqa: BLE001 - any is a failure
                errors.append(exc)

    reader = threading.Thread(target=read)
    reader.start()
    try:
        for i in range(0, 3000, 100):
            saves.store(entries[i:i + 100])
    finally:
        done.set()
        reader.join()
    assert errors == [] and len(saves.STORE) == 3000


def test_10000_keeper_rows_through_the_route_cost_the_cache_well_under_a_second(client, monkeypatch):
    import time
    spent = []
    real = saves_ingest.store_paddy

    def timed(entries, *a, **k):
        t = time.perf_counter()
        real(entries, *a, **k)
        spent.append(time.perf_counter() - t)

    monkeypatch.setattr(saves_ingest, "store_paddy", timed)
    rows = [{"home": f"Home {g}", "away": f"Away {g}", "kickoff": "2026-10-18T15:00:00Z",
             "market": "keeper_saves", "side": side, "team": f"{side.title()} {g}", "n": n,
             "price": 2.0}
            for g in range(625) for side in ("home", "away") for n in range(3, 11)]
    assert len(rows) == 10000
    r = client.post("/paddy/most-prices", headers={"X-API-Key": "k-123"}, json={"prices": rows})
    assert r.json() == {"stored": 10000, "rejected": []}
    assert len(saves.PADDY_STORE) == 10000
    assert spent and spent[0] < 0.5


def _row(**extra):
    return {"home": "Arsenal", "away": "Chelsea", "kickoff": "2026-10-18T15:00:00Z", "team": "Chelsea",
            "side": "away", "line": 3.5, "over": 2.0, **extra}


def test_a_fair_is_aged_from_when_it_was_made_not_from_each_resend(client):
    """bb_saves_coupon re-sends the same table every minute between its
    refreshes; `fresh_at` says when the fair was made, so it leaves the
    board FAIR_MAX_AGE_S after that, however often it is re-sent."""
    now = datetime.now(timezone.utc)
    made = now - timedelta(seconds=saves.FAIR_MAX_AGE_S - 60)
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"},
                    json={"prices": [_row(fresh_at=made.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    assert r.json() == {"stored": 1, "rejected": []}
    (entry,) = saves.STORE.values()
    assert abs((entry.received - made).total_seconds()) < 1
    args = dict(prices=[_paddy(n=4, price=2.5)])
    assert len(saves.saves_value([_event()], min_edge=0.0, now=now, **args)) == 1
    later = now + timedelta(seconds=120)                  # re-sent all the while: still past the limit
    client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"},
                json={"prices": [_row(fresh_at=made.strftime("%Y-%m-%dT%H:%M:%SZ"))]})
    assert saves.saves_value([_event()], min_edge=0.0, now=later,
                             prices=[_paddy(n=4, price=2.5, received=later)]) == []


def test_a_fair_without_fresh_at_is_aged_from_its_post_as_before(client):
    before = datetime.now(timezone.utc)
    client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [_row()]})
    (entry,) = saves.STORE.values()
    assert entry.made is None and entry.received >= before


def test_a_fresh_at_in_the_future_counts_as_the_post_and_an_unreadable_one_is_refused(client):
    before = datetime.now(timezone.utc)
    r = client.post("/paddy/saves-fair", headers={"X-API-Key": "k-123"}, json={"prices": [
        _row(fresh_at="2099-01-01T00:00:00Z"), _row(line=4.5, fresh_at="yesterday")]})
    assert r.json() == {"stored": 1, "rejected": [
        {"match": "Arsenal v Chelsea", "line": 4.5, "reason": "fresh_at unreadable"}]}
    (entry,) = saves.STORE.values()
    assert before <= entry.received <= datetime.now(timezone.utc)
