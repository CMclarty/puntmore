"""Goalkeeper saves and team fouls are Callum's alone (17 Dec 2026): served
only to the grant "*" on the Paddy feed, the kept board and the value feed."""
from app.cards.feed import OWNER_MARKETS, for_caller
from app.main import app
from app.schemas import CardFeedBet, CardFeedItem
from app.security import user_permissions


def _bet(market, value):
    return CardFeedBet(pick=f"a {market} pick", odds=2.0, fair=2.0 / (1 + value), value=value,
                       market=market, line=3.5, side="Over")


def _item(eid, *bets):
    return CardFeedItem(event_id=eid, match="Hull vs Tottenham", commence_time="2026-12-19T15:00:00Z",
                        best_value=max(b.value for b in bets), bets=list(bets))


def _feed():
    return [_item("a", _bet("saves", 0.30), _bet("corners", 0.02)),
            _item("b", _bet("fouls", 0.10)),
            _item("c", _bet("sot", 0.05), _bet("cards", 0.01))]


def test_the_owner_sees_every_market():
    assert OWNER_MARKETS == ("saves", "fouls")
    assert for_caller(_feed(), "*") == _feed()


def test_anyone_else_gets_no_saves_and_no_fouls():
    got = for_caller(_feed(), "cards+hills")
    # the fouls-only game is gone; the rest are ranked by what is left
    assert [(i.event_id, [b.market for b in i.bets], i.best_value) for i in got] == [
        ("c", ["sot", "cards"], 0.05), ("a", ["corners"], 0.02)]


def test_the_paddy_feed_route_filters_by_the_callers_grant(monkeypatch):
    from fastapi.testclient import TestClient
    client = TestClient(app)
    from app.routers import cards as router
    monkeypatch.setattr(router, "build_feed", lambda *_: _feed())
    markets = lambda: {b["market"] for i in client.get("/paddy/feed").json() for b in i["bets"]}
    assert markets() == {"saves", "fouls", "sot", "corners", "cards"}      # the fixture's "*"
    app.dependency_overrides[user_permissions] = lambda: "cards"
    assert markets() == {"sot", "corners", "cards"}
