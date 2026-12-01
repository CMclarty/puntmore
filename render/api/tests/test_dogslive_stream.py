"""Live dogs: the REAL stream route, through the real middleware and real auth, on a real server.

TestClient cannot hold open a response that never ends, so these run the app under uvicorn on a
local port (no lifespan: no scheduler, no vendors) and read the stream off a socket. The database
is a file on a QueuePool sized like production's default (5 + 10), so a stream that held its
connection would show in `checkedout()` and, past fifteen, would hang every signed-in route.
"""
import json
import socket
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import apikeys
from app.config import settings
from app.database import Base, get_db
from app.dogslive.store import LiveStore
from app.main import app
from app.models import User
from app.routers import dogslive as dogslive_router
from app.security import hash_password, require_user, user_permissions

from tests.test_dogslive import state

INGEST = "stream-test-ingest-key"


def _wait(cond, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


@pytest.fixture
def served(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'live.db'}", connect_args={"check_same_thread": False},
                           pool_size=5, max_overflow=10, pool_timeout=3)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    db = Session()
    try:
        reader = apikeys.create(db, "phone", "dogslive")[1]
        db.add(User(username="callum-test", password_hash=hash_password("a-long-test-password"),
                    permissions="dogslive"))
        db.commit()
    finally:
        db.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides.pop(user_permissions, None)      # real auth
    app.dependency_overrides.pop(require_user, None)
    monkeypatch.setattr(settings, "saves_ingest_key", INGEST)
    monkeypatch.setattr(dogslive_router, "KEEPALIVE_S", 1)
    app.state.dogslive = LiveStore()

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning",
                                           lifespan="off", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    assert _wait(lambda: server.started, 10), "uvicorn did not start"
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield SimpleNamespace(base=f"http://127.0.0.1:{port}", port=port, engine=engine,
                              key=reader, store=app.state.dogslive)
    finally:
        server.should_exit = True
        thread.join(10)
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides[require_user] = lambda: "testuser"
        app.dependency_overrides[user_permissions] = lambda: "*"
        app.state.dogslive = LiveStore()
        engine.dispose()


class Stream:
    """One open GET /dogs-live/stream, read line by line off its socket."""

    def __init__(self, port, headers):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        extra = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
        self.sock.sendall((f"GET /dogs-live/stream HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                           f"Accept: text/event-stream\r\n{extra}\r\n").encode())
        self.file = self.sock.makefile("rb")
        self.status = int(self.file.readline().split()[1])

    def event(self) -> dict:
        while True:
            line = self.file.readline()
            if not line:
                raise EOFError("stream ended")
            text = line.decode().strip()
            if text.startswith("data: "):
                return json.loads(text[len("data: "):])

    def close(self):
        self.file.close()
        self.sock.close()


def post(base, body):
    return httpx.post(f"{base}/dogs-live/state", json=body, headers={"X-API-Key": INGEST}, timeout=10)


def test_the_real_stream_opens_on_the_current_state_then_sends_each_post(served):
    s = Stream(served.port, {"X-API-Key": served.key})
    try:
        assert s.status == 200
        assert s.event()["state"] is None                         # nothing posted yet
        assert post(served.base, state()).status_code == 200
        got = s.event()["state"]
        assert got["race"]["track"] == "Dummy Park" and got["received_at"]
        assert [r["id"] for r in got["races"]] == ["r1", "r2"] and got["race"]["id"] == "r1"
        assert post(served.base, state(fair={**state()["fair"], "odds": 3.5})).status_code == 200
        assert s.event()["state"]["fair"]["odds"] == 3.5
    finally:
        s.close()


def test_a_page_that_goes_releases_its_waiter(served):
    s = Stream(served.port, {"X-API-Key": served.key})
    s.event()
    assert _wait(lambda: served.store.waiting() == 1)
    s.close()
    assert _wait(lambda: served.store.waiting() == 0), "the stream kept waiting after the page went"


def test_an_open_stream_holds_no_database_connection(served):
    post(served.base, state())
    s = Stream(served.port, {"X-API-Key": served.key})
    try:
        assert s.event()["state"]["race"]["track"] == "Dummy Park"
        assert served.engine.pool.checkedout() == 0
    finally:
        s.close()


def test_a_signed_in_stream_holds_no_database_connection(served):
    with httpx.Client(base_url=served.base, timeout=10) as web:
        assert web.post("/auth/login", json={"username": "callum-test",
                                             "password": "a-long-test-password"}).status_code == 200
        cookie = "; ".join(f"{k}={v}" for k, v in web.cookies.items())
    s = Stream(served.port, {"Cookie": cookie})
    try:
        assert s.status == 200 and "state" in s.event()
        assert served.engine.pool.checkedout() == 0
    finally:
        s.close()


def test_thirty_open_streams_do_not_stop_the_json_route(served):
    post(served.base, state())
    streams = [Stream(served.port, {"X-API-Key": served.key}) for _ in range(30)]
    try:
        for s in streams:
            assert s.status == 200 and s.event()["state"]["race"]["track"] == "Dummy Park"
        assert served.engine.pool.checkedout() == 0
        started = time.monotonic()
        r = httpx.get(f"{served.base}/dogs-live/state", headers={"X-API-Key": served.key}, timeout=10)
        assert r.status_code == 200 and r.json()["state"]["race"]["track"] == "Dummy Park"
        assert time.monotonic() - started < 2
    finally:
        for s in streams:
            s.close()


def test_the_stream_still_refuses_without_the_grant(served):
    for headers, want in (({}, 401), ({"X-API-Key": "wrong"}, 401), ({"X-API-Key": INGEST}, 403)):
        s = Stream(served.port, headers)
        try:
            assert s.status == want, headers
        finally:
            s.close()
    assert served.engine.pool.checkedout() == 0
