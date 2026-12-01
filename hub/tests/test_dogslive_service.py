"""Live dogs fair prices: the Hub service. It does the sums on the Hub and posts the result to
Render about once a second, only when something changed, with a heartbeat; a failed post never
ends it, and the key is never logged."""
from __future__ import annotations

import json
import logging
import random
import urllib.error
from datetime import datetime, timedelta, timezone

import pytest

from puntmore_hub.dogslive import service
from puntmore_hub.dogslive.source import DummySource, Race, Snapshot

T0 = datetime(2026, 12, 1, 19, 0, 0, tzinfo=timezone.utc)
RACE = Race(track="Dummy Park", off=datetime(2026, 12, 1, 19, 4, tzinfo=timezone.utc))
TRAPS = {1: (8.2, 8.8), 2: (5.6, 5.8), 3: (9.6, 11.0), 4: (4.5, 4.7), 5: (17.5, None), 6: (3.05, 3.15)}
SECRET = "k-not-a-real-key-123"
OK = (200, None)


def snap(traps=None, at=T0) -> Snapshot:
    return Snapshot(source="dummy", race=RACE, traps=dict(traps or TRAPS), priced_at=at)


class Fixed:
    """A source that serves what the test puts in it."""
    name = "dummy"

    def __init__(self, *snaps):
        self.snaps = list(snaps)
        self.reads = 0

    def read(self, now):
        self.reads += 1
        s = self.snaps[0] if len(self.snaps) == 1 else self.snaps.pop(0)
        if isinstance(s, Exception):
            raise s
        return s if s is None else Snapshot(s.source, s.race, s.traps, now)


class Clock:
    def __init__(self):
        self.t = 0.0

    def mono(self):
        return self.t

    def wall(self):
        return T0 + timedelta(seconds=self.t)

    def sleep(self, s):
        self.t += max(s, 0)


@pytest.fixture
def on(cfg):
    return cfg.with_overrides(dogslive=True, render_http="https://render.example/", render_api_key=SECRET)


def test_the_payload_carries_the_race_the_traps_and_the_four_fair_prices():
    p = service.build_payload(snap())
    assert p["source"] == "dummy"
    assert p["race"] == {"track": "Dummy Park", "off": "2026-12-01T19:04:00+00:00"}
    assert p["traps"][0] == {"trap": 1, "back": 8.2, "lay": 8.8}
    assert p["traps"][4] == {"trap": 5, "back": 17.5, "lay": None}
    assert set(p["fair"]) == {"inside", "outside", "odds", "evens"}
    assert all(isinstance(v, float) and v > 1 for v in p["fair"].values())   # decimals only
    assert p["priced_at"] == "2026-12-01T19:00:00+00:00"
    json.dumps(p)


def test_a_missing_trap_is_not_in_the_payload():
    traps = {t: v for t, v in TRAPS.items() if t != 2}
    assert [r["trap"] for r in service.build_payload(snap(traps))["traps"]] == [1, 3, 4, 5, 6]


def test_post_sends_the_key_as_x_api_key_to_the_state_route(on):
    seen = {}

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    def opener(req, timeout):
        seen.update(url=req.full_url, method=req.get_method(), key=req.get_header("X-api-key"),
                    body=json.loads(req.data), ctype=req.get_header("Content-type"), timeout=timeout)
        return Resp()

    assert service.post_state(on, {"a": 1}, opener=opener) == (200, None)
    assert seen["url"] == "https://render.example/api/dogs-live/state"
    assert seen["method"] == "POST" and seen["key"] == SECRET and seen["body"] == {"a": 1}
    assert seen["ctype"] == "application/json" and seen["timeout"] <= 5


def _refusing(status, body: bytes):
    import io

    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, status, "refused", {}, io.BytesIO(body))
    return opener


def test_post_answers_a_refusal_with_its_status_and_renders_detail(on):
    body = json.dumps({"detail": [{"loc": ["body", "fair"], "msg": "Field required"}]}).encode()
    status, detail = service.post_state(on, {}, opener=_refusing(422, body))
    assert status == 422 and "Field required" in detail and "fair" in detail
    assert service.post_state(on, {}, opener=_refusing(403, b'{"detail": "Insufficient permissions"}')) == (
        403, "Insufficient permissions")
    assert service.post_state(on, {}, opener=_refusing(502, b"<html>Bad gateway</html>")) == (
        502, "<html>Bad gateway</html>")
    long = service.post_state(on, {}, opener=_refusing(400, b"x" * 5000))[1]
    assert len(long) == service.DETAIL_CHARS


def test_the_key_never_reaches_the_detail(on):
    _, detail = service.post_state(on, {}, opener=_refusing(401, json.dumps({"detail": f"bad key {SECRET}"}).encode()))
    assert SECRET not in detail and "[key]" in detail


def test_a_network_failure_is_none(on):
    def down(req, timeout):
        raise urllib.error.URLError("connection refused")
    assert service.post_state(on, {}, opener=down) == (None, None)


def test_a_refusal_is_logged_with_renders_detail_and_never_the_key(on, caplog):
    clock = Clock()
    with caplog.at_level(logging.INFO, logger="puntmore.dogslive"):
        service.run(on, Fixed(snap()), post=lambda cfg, p: (422, "priced_at is more than 120s ahead"),
                    sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=3)
    assert "answered 422: priced_at is more than 120s ahead" in caplog.text
    assert caplog.text.count("answered 422") == 1          # the same refusal is not repeated each pass
    assert SECRET not in caplog.text


def test_only_a_change_is_posted_with_a_heartbeat_in_between(on):
    clock, sent = Clock(), []
    src = Fixed(snap())                    # the same prices every second
    service.run(on, src, post=lambda cfg, p: sent.append((clock.t, p)) or OK,
                sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=11)
    assert src.reads == 11
    # Unchanged prices: the first post, then a heartbeat every HEARTBEAT_S, never more often.
    times = [t for t, _ in sent]
    assert times[0] == 0
    assert all(b - a >= service.HEARTBEAT_S for a, b in zip(times, times[1:]))
    assert all(b - a <= service.HEARTBEAT_S + service.EVERY_S for a, b in zip(times, times[1:]))
    assert len(sent) == 1 + 10 // service.HEARTBEAT_S
    # Each heartbeat carries the newest read time.
    last_t, last = sent[-1]
    assert last["priced_at"] == (T0 + timedelta(seconds=last_t)).isoformat()
    assert service.HEARTBEAT_S <= 5


def test_a_change_is_posted_at_once(on):
    clock, sent = Clock(), []
    moved = dict(TRAPS)
    moved[1] = (8.0, 8.6)
    src = Fixed(snap(), snap(), snap(moved), snap(moved))
    service.run(on, src, post=lambda cfg, p: sent.append(clock.t) or OK,
                sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=4)
    assert sent == [0, 2]


def test_posts_are_about_a_second_apart_while_prices_move(on):
    clock, sent = Clock(), []
    src = DummySource(rng=random.Random(7), lay_missing_p=0.0)
    service.run(on, src, post=lambda cfg, p: sent.append(clock.t) or OK,
                sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=10)
    assert len(sent) >= 8
    assert all(b - a >= service.EVERY_S for a, b in zip(sent, sent[1:]))


def test_a_failed_post_is_tried_again_next_second_and_never_ends_the_service(on, caplog):
    clock, calls = Clock(), []
    answers = [(None, None), (500, None), RuntimeError("boom"), OK, OK]

    def post(cfg, p):
        calls.append(clock.t)
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    with caplog.at_level(logging.INFO, logger="puntmore.dogslive"):
        done = service.run(on, Fixed(snap()), post=post, sleep=clock.sleep, clock=clock.mono,
                           now=clock.wall, passes=5)
    assert done == 5
    # Not delivered: tried again on the next passes, backing off 1 s, 2 s, 5 s, until Render
    # answers 2xx; then quiet until the heartbeat.
    assert calls == [0, 1, 3, 8]
    assert SECRET not in caplog.text


def test_a_failing_source_never_ends_the_service(on):
    clock, sent = Clock(), []
    src = Fixed(RuntimeError("source broke"), snap(), snap())
    assert service.run(on, src, post=lambda cfg, p: sent.append(clock.t) or OK,
                       sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=3) == 3
    assert sent == [1]


def test_no_race_posts_nothing(on):
    clock, sent = Clock(), []
    service.run(on, Fixed(None), post=lambda cfg, p: sent.append(p) or OK,
                sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=3)
    assert sent == []


def test_off_unless_the_flag_is_set(cfg, caplog):
    off = cfg.with_overrides(dogslive=False, render_http="https://render.example", render_api_key=SECRET)
    with caplog.at_level(logging.INFO, logger="puntmore.dogslive"):
        assert service.main(off, source=Fixed(snap()), passes=3) == 0
    assert "PUNTMORE_DOGSLIVE" in caplog.text


def test_on_without_render_configured_says_so_and_posts_nothing(cfg, caplog):
    blank = cfg.with_overrides(dogslive=True, render_http="", render_api_key="")
    with caplog.at_level(logging.INFO, logger="puntmore.dogslive"):
        assert service.main(blank, source=Fixed(snap()), passes=3) == 0
    assert "PUNTMORE_RENDER_HTTP" in caplog.text


@pytest.mark.parametrize("value,want", [("1", "True"), ("0", "False"), (None, "False")])
def test_the_flag_is_read_from_the_env(tmp_path, value, want):
    """Off unless PUNTMORE_DOGSLIVE is set, like PUNTMORE_AW26_READ. A fresh interpreter, with
    the Hub's root in an empty directory so no real .env is read."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = {k: v for k, v in os.environ.items() if k != "PUNTMORE_DOGSLIVE"}
    env["PUNTMORE_HUB_ROOT"] = str(tmp_path)
    env["PYTHONPATH"] = str(Path(service.__file__).resolve().parents[2])
    if value is not None:
        env["PUNTMORE_DOGSLIVE"] = value
    out = subprocess.run([sys.executable, "-c", "from puntmore_hub.config import Settings; print(Settings().dogslive)"],
                         env=env, capture_output=True, text=True, check=True).stdout.strip()
    assert out == want


def test_the_unit_runs_the_service_and_update_restarts_it():
    from pathlib import Path

    from puntmore_hub import update
    unit = (Path(__file__).resolve().parent.parent / "deploy" / "systemd" / "puntmore-dogslive.service").read_text()
    assert "puntmore dogslive" in unit and "[Install]" in unit
    assert "puntmore-dogslive.service" in update.UNITS


def test_failing_posts_back_off_to_ten_seconds_and_reset_on_success(on):
    clock, calls = Clock(), []
    answers = [(None, None)] * 6 + [OK]
    moved = dict(TRAPS)
    moved[1] = (8.0, 8.6)

    def post(cfg, p):
        calls.append(clock.t)
        return answers.pop(0) if answers else OK

    src = Fixed(*([snap()] * 7 + [snap(moved), snap(moved)]))
    service.run(on, src, post=post, sleep=clock.sleep, clock=clock.mono, now=clock.wall, passes=9)
    # Gaps 1, 2, 5, 10, 10, 10 while failing; then a success, and the change after it goes a
    # second later.
    assert calls == [0, 1, 3, 8, 18, 28, 38, 39]
    assert [service.wait_after(n) for n in range(6)] == [1.0, 1.0, 2.0, 5.0, 10.0, 10.0]
