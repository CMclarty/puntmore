"""Live dogs fair prices (`app/dogslive/`, `routers/dogslive.py`): Render only relays.

The Hub posts the latest state on the `ingest` grant (`POST /api/dogs-live/state`); Render keeps
the newest in memory with the time it arrived and serves it to an account granted `dogslive`,
as JSON (`GET /api/dogs-live/state`) and as a Server-Sent Events stream
(`GET /api/dogs-live/stream`). Nothing is stored in the database.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import apikeys
from app.config import settings
from app.database import Base, get_db
from app.dogslive.store import LiveStore, stream_events
from app.main import app
from app.routers import dogslive as dogslive_router
from app.security import require_user, user_permissions

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False},
                       poolclass=StaticPool)
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
KEY = "static-ingest-key"


def _db():
    db = Session()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def world(monkeypatch):
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = _db
    monkeypatch.setattr(settings, "saves_ingest_key", KEY)
    app.state.dogslive = LiveStore()
    yield
    app.dependency_overrides.pop(get_db, None)
    app.state.dogslive = LiveStore()
    Base.metadata.drop_all(bind=engine)


def now_iso(seconds=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def state(**over):
    body = {
        "source": "dummy",
        "races": [{"id": "r2", "track": "Pretend Lane", "off": "2026-12-01T19:08:00+00:00"},
                  {"id": "r1", "track": "Dummy Park", "off": "2026-12-01T19:04:00+00:00"}],
        "race": {"id": "r1", "track": "Dummy Park", "off": "2026-12-01T19:04:00+00:00"},
        "traps": [{"trap": 1, "back": 8.2, "lay": 8.8}, {"trap": 2, "back": 5.6, "lay": 5.8},
                  {"trap": 3, "back": 9.6, "lay": 11.0}, {"trap": 4, "back": 4.5, "lay": 4.7},
                  {"trap": 5, "back": 17.5, "lay": None}, {"trap": 6, "back": 3.05, "lay": 3.15}],
        "fair": {"inside": 2.52, "outside": 1.66, "odds": 3.67, "evens": 1.37},
        "priced_at": now_iso(),
    }
    body.update(over)
    return body


def post(body, key=KEY):
    return TestClient(app).post("/dogs-live/state", json=body, headers={"X-API-Key": key})


# --- the post -------------------------------------------------------------------------------

def test_a_post_is_kept_with_the_time_it_arrived():
    r = post(state())
    assert r.status_code == 200, r.text
    got = TestClient(app).get("/dogs-live/state").json()
    assert got["state"]["race"]["track"] == "Dummy Park"
    assert got["state"]["source"] == "dummy"
    assert got["state"]["traps"][4] == {"trap": 5, "back": 17.5, "lay": None}
    assert got["state"]["fair"] == {"inside": 2.52, "outside": 1.66, "odds": 3.67, "evens": 1.37}
    arrived = datetime.fromisoformat(got["state"]["received_at"])
    assert abs((datetime.now(timezone.utc) - arrived).total_seconds()) < 5
    assert datetime.fromisoformat(r.json()["received_at"]) == arrived
    assert datetime.fromisoformat(got["server_time"]) >= arrived


def test_the_card_is_relayed_in_off_time_order_with_the_race_in_focus():
    assert post(state()).status_code == 200
    got = TestClient(app).get("/dogs-live/state").json()["state"]
    assert [r["id"] for r in got["races"]] == ["r1", "r2"]
    assert got["races"][0] == {"id": "r1", "track": "Dummy Park", "off": "2026-12-01T19:04:00Z"}
    assert got["race"]["id"] == "r1"


def test_a_post_from_a_hub_before_the_race_list_is_still_taken():
    """Mid-deploy the Hub may still send the old shape: no `races`, no race id."""
    old = state(race={"track": "Dummy Park", "off": "2026-12-01T19:04:00+00:00"})
    del old["races"]
    assert post(old).status_code == 200
    got = TestClient(app).get("/dogs-live/state").json()["state"]
    assert got["races"] == [] and got["race"]["id"] is None


@pytest.mark.parametrize("races,race_id,why", [
    ([{"id": "r1", "track": "Dummy Park", "off": "2026-12-01T19:04:00Z"},
      {"id": "r1", "track": "Pretend Lane", "off": "2026-12-01T19:08:00Z"}], "r1", "twice"),
    ([{"track": "Dummy Park", "off": "2026-12-01T19:04:00Z"}], "r1", "needs an id"),
    ([{"id": "r2", "track": "Pretend Lane", "off": "2026-12-01T19:08:00Z"}], "r1", "not on the card"),
    ([{"id": "r1", "track": "Dummy Park", "off": "2026-12-01T19:04:00Z"}], None, "not on the card"),
    ([{"id": "r1", "track": "Pretend Lane", "off": "2026-12-01T19:04:00Z"}], "r1", "does not match"),
    ([{"id": f"r{i}", "track": "Dummy Park", "off": "2026-12-01T19:04:00Z"} for i in range(201)], "r1",
     "200"),
    ([{"id": "", "track": "Dummy Park", "off": "2026-12-01T19:04:00Z"}], "", "at least 1"),
])
def test_a_bad_card_is_refused_and_keeps_nothing(races, race_id, why):
    race = {"track": "Dummy Park", "off": "2026-12-01T19:04:00+00:00"}
    if race_id is not None:
        race["id"] = race_id
    r = post(state(races=races, race=race))
    assert r.status_code == 422 and why in r.text, r.text
    assert TestClient(app).get("/dogs-live/state").json()["state"] is None


def test_before_any_post_the_state_is_null():
    got = TestClient(app).get("/dogs-live/state").json()
    assert got["state"] is None and got["server_time"]


def test_the_latest_post_wins():
    post(state())
    # The first race has gone off: the focus moved to the next, and the list lost the first.
    second = state(races=[{"id": "r2", "track": "Pretend Lane", "off": "2026-12-01T19:08:00+00:00"}],
                   race={"id": "r2", "track": "Pretend Lane", "off": "2026-12-01T19:08:00+00:00"},
                   fair={**state()["fair"], "evens": 1.4})
    assert post(second).status_code == 200
    got = TestClient(app).get("/dogs-live/state").json()["state"]
    assert got["race"]["off"].startswith("2026-12-01T19:08") and got["race"]["id"] == "r2"
    assert [r["id"] for r in got["races"]] == ["r2"]
    assert got["fair"]["evens"] == 1.4


def test_a_group_with_no_price_may_be_null():
    body = state(fair={**state()["fair"], "evens": None})
    assert post(body).status_code == 200


@pytest.mark.parametrize("bad", [
    {"traps": [{"trap": 7, "back": 2.0, "lay": 2.1}]},                         # no trap 7
    {"traps": [{"trap": 1, "back": 2.0, "lay": 2.1}, {"trap": 1, "back": 2.2, "lay": 2.3}]},  # twice
    {"traps": [{"trap": 1, "back": 0.9, "lay": 2.1}]},                         # under evens... below 1
    {"traps": [{"trap": 1, "back": 2.5, "lay": 2.1}]},                         # lay under back
    {"traps": [{"trap": t, "back": 2.0, "lay": 2.1} for t in (1, 2, 3, 4, 5, 6, 1)]},  # seven
    {"fair": {"inside": 2.0}},                                                 # groups missing
    {"fair": {**state()["fair"], "inside": {"decimal": 2.0, "fraction": "1/1"}}},  # decimals only
    {"fair": {**state()["fair"], "inside": 0.5}},
    {"race": {"track": "", "off": "2026-12-01T19:04:00+00:00"}},
    {"race": {"track": "x" * 81, "off": "2026-12-01T19:04:00+00:00"}},
    {"source": "Dummy Prices!"},
    {"priced_at": "not a time"},
    {"extra": 1},
])
def test_a_bad_post_is_refused_and_keeps_nothing(bad):
    r = post(state(**bad))
    assert r.status_code == 422, (bad, r.text)
    assert TestClient(app).get("/dogs-live/state").json()["state"] is None


def test_a_post_read_well_ahead_of_renders_clock_is_refused():
    r = post(state(priced_at=now_iso(600)))
    assert r.status_code == 422 and "clock" in r.text


# --- grants ---------------------------------------------------------------------------------

@pytest.fixture
def real_auth():
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(user_permissions, None)
    yield
    app.dependency_overrides[require_user] = lambda: "testuser"
    app.dependency_overrides[user_permissions] = lambda: "*"


def _client(name, tools):
    db = Session()
    try:
        return apikeys.create(db, name, tools)[1]
    finally:
        db.close()


def test_the_post_takes_the_ingest_grant_and_nothing_else(real_auth, monkeypatch):
    monkeypatch.setattr(settings, "saves_ingest_key", "")
    hub = _client("hub-box", "ingest,aw26,cards,accabonus")     # the Hub's key today
    reader = _client("phone", "dogslive")
    assert post(state(), key=hub).status_code == 200
    assert post(state(), key=reader).status_code == 403
    assert TestClient(app).post("/dogs-live/state", json=state()).status_code in (401, 503)
    assert TestClient(app).post("/dogs-live/state", json=state(),
                                headers={"X-API-Key": "wrong"}).status_code in (401, 503)


def test_a_session_is_never_the_ingest_grant(real_auth):
    """Signed in as a `*` account, with no key: the post is still refused, and nothing kept."""
    from app.models import User
    from app.security import hash_password
    db = Session()
    try:
        db.add(User(username="callum-test", password_hash=hash_password("a-long-test-password"),
                    permissions="*"))
        db.commit()
    finally:
        db.close()
    api = TestClient(app)
    assert api.post("/auth/login", json={"username": "callum-test",
                                         "password": "a-long-test-password"}).status_code == 200
    assert api.get("/dogs-live/state").status_code == 200            # the session works...
    assert api.post("/dogs-live/state", json=state()).status_code == 401   # ...but is not ingest
    assert api.get("/dogs-live/state").json()["state"] is None


def test_the_static_ingest_key_may_post(real_auth):
    assert post(state(), key=KEY).status_code == 200


def test_the_gets_need_the_dogslive_grant(real_auth):
    hub = _client("hub-box", "ingest,aw26,cards,accabonus")
    reader = _client("phone", "dogslive")
    api = TestClient(app)
    for path in ("/dogs-live/state", "/dogs-live/stream"):
        assert api.get(path).status_code == 401                                    # nobody
        assert api.get(path, headers={"X-API-Key": hub}).status_code == 403        # no dogslive
    assert api.get("/dogs-live/state", headers={"X-API-Key": reader}).status_code == 200


def test_an_account_without_the_grant_is_refused():
    app.dependency_overrides[user_permissions] = lambda: "pnl+props"
    try:
        api = TestClient(app)
        assert api.get("/dogs-live/state").status_code == 403
        assert api.get("/dogs-live/stream").status_code == 403
        app.dependency_overrides[user_permissions] = lambda: "dogslive"
        assert api.get("/dogs-live/state").status_code == 200
    finally:
        app.dependency_overrides[user_permissions] = lambda: "*"


def test_dogslive_is_a_grant_a_tool_on_me_and_off_with_its_flag(monkeypatch):
    from app import site
    from app.security import ALL_GRANTS, ALL_TOOLS, enabled_tools, grantable_tools, parse_permissions
    assert "dogslive" in ALL_TOOLS and "dogslive" in ALL_GRANTS and "dogslive" in site.ME_TOOLS
    assert "dogslive" in enabled_tools() and "dogslive" in grantable_tools()
    assert "dogslive" in parse_permissions("*")
    monkeypatch.setattr(settings, "enable_dogslive", False)
    assert "dogslive" not in enabled_tools()


def test_the_routes_do_not_touch_the_dogs_pnl_ledger():
    paths = set(app.openapi()["paths"])
    assert {"/dogs-live/state", "/dogs-live/stream"} <= paths
    assert "/pnl/{category}/bets" in paths                 # the Dogs P&L ledger, untouched
    assert not any(p.startswith("/pnl/dogs-live") or p.startswith("/dogs/") for p in paths)


# --- the stream -----------------------------------------------------------------------------

def _events(chunks):
    return [json.loads(line[len("data: "):]) for c in chunks for line in c.splitlines()
            if line.startswith("data: ")]


def _never():
    async def disconnected():
        return False
    return disconnected


def test_the_stream_sends_the_current_state_on_connect_then_each_new_one():
    async def go():
        store = LiveStore()
        store.put(state())
        gen = stream_events(store, _never(), keepalive_s=5)
        first = await gen.__anext__()
        later = asyncio.ensure_future(gen.__anext__())
        await asyncio.sleep(0.01)
        assert not later.done()                       # nothing new: it waits
        store.put(state(fair={**state()["fair"], "odds": 3.5}))
        second = await asyncio.wait_for(later, 1)
        await gen.aclose()
        return first, second
    first, second = asyncio.run(go())
    (a,), (b,) = _events([first]), _events([second])
    assert a["state"]["fair"]["odds"] == 3.67 and a["server_time"]
    assert [r["id"] for r in a["state"]["races"]] == ["r2", "r1"]   # the store relays as given
    assert b["state"]["fair"]["odds"] == 3.5
    assert first.endswith("\n\n") and second.endswith("\n\n")


def test_the_stream_sends_null_before_any_post_and_a_comment_to_keep_open():
    async def go():
        store = LiveStore()
        gen = stream_events(store, _never(), keepalive_s=0.01)
        out = [await gen.__anext__(), await gen.__anext__()]
        await gen.aclose()
        return out
    first, keep = asyncio.run(go())
    assert _events([first])[0]["state"] is None
    assert keep.startswith(":") and keep.endswith("\n\n")


def test_the_stream_ends_when_the_page_goes():
    async def go():
        async def gone():
            return True
        gen = stream_events(LiveStore(), gone, keepalive_s=0.01)
        await gen.__anext__()                         # the current state, always
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()
    asyncio.run(go())


def test_the_stream_route_is_server_sent_events_and_opens_on_the_current_state(monkeypatch):
    """The real stream never ends, which TestClient cannot read; the route is served the first
    event of the real generator only."""
    post(state())

    def first_only(store, is_disconnected, keepalive_s):
        async def gen():
            real = stream_events(store, is_disconnected, keepalive_s)
            yield await real.__anext__()
            await real.aclose()
        return gen()
    monkeypatch.setattr(dogslive_router, "stream_events", first_only)
    r = TestClient(app).get("/dogs-live/stream")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-cache"
    assert _events([r.text])[0]["state"]["race"]["track"] == "Dummy Park"


def test_the_keepalive_is_fifteen_seconds():
    assert dogslive_router.KEEPALIVE_S == 15
