"""The loop, on a fake Chrome serving the real fixtures: two pages at most, sign-in once per logout,
the race in focus read each second, the tab moved at the off, and a stop on anything it must not
answer. Nothing here loads a real page."""
from __future__ import annotations

import json

import pytest

from dogsreader import pages, reader, signin
from dogsreader.handoff import read_json
from dogsreader.tests.fakes import NEWCASTLE, SHEFFIELD, Clock, Context, Site

CREDS = ("dummy-user", "pw-Not-Real-42")


def make(cfg, site=None, creds=CREDS):
    site = site or Site()
    ctx = Context(site)
    clock = Clock()
    r = reader.Reader(cfg, ctx, mono=clock.mono, wall=clock.wall, now=clock.now, creds=lambda c: creds)
    return r, ctx, site, clock


def run(r, clock, n):
    for _ in range(n):
        r.tick()
        clock.step()


def live(cfg):
    return read_json(cfg.live_file)


def test_it_signs_in_on_the_card_then_opens_one_race_and_hands_over_its_prices(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    assert site.loads[0] == pages.CARD_URL
    assert ("fill", pages.USER_FIELD, CREDS[0]) in ctx.actions
    assert ("click", pages.SUBMIT_BUTTON) in ctx.actions
    assert site.loads[1] == pages.market_url(SHEFFIELD)     # the race page opens once signed in
    doc = live(cfg)
    assert doc["signed_in"] is True and doc["source"] == "betfair"
    assert doc["focus"]["id"] == SHEFFIELD and doc["focus"]["live"] is True
    assert doc["focus"]["traps"][0] == {"trap": 1, "back": 4.1, "lay": 4.4}
    assert len(doc["card"]) == 102
    assert ctx.most_pages <= 2
    status = read_json(cfg.status_file)
    assert status["state"] == "reading" and status["live"] is True and status["signed_in"] is True


def test_only_the_card_and_one_race_are_ever_loaded_and_the_dom_is_read_without_loads(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 120)                         # two minutes, the same race in focus
    assert site.loads == [pages.CARD_URL, pages.market_url(SHEFFIELD)]


def test_at_the_off_the_same_tab_moves_to_the_next_race(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    race_tab = r.race_page
    clock.t = (reader.next_race(r.card, clock.now()).off - clock.now()).total_seconds() + clock.t
    run(r, clock, 8)                           # the off passes: 11:01:00 to the second
    assert site.loads[-1] == pages.market_url(NEWCASTLE)
    assert r.race_page is race_tab and len(ctx.pages) == 2
    doc = live(cfg)
    assert doc["focus"]["id"] == NEWCASTLE and doc["focus"]["live"] is True


def test_the_card_is_reloaded_every_fifteen_minutes_not_more(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    clock.step(reader.CARD_RELOAD_S - 20)
    run(r, clock, 5)
    assert site.loads.count(pages.CARD_URL) == 1
    run(r, clock, 20)
    assert site.loads.count(pages.CARD_URL) == 2


def test_a_pop_up_page_is_closed_so_two_pages_at_most(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    stray = ctx.new_page()
    run(r, clock, 1)
    assert stray.closed and len(ctx.pages) == 2


def test_signed_out_prices_are_never_handed_over(cfg):
    r, ctx, site, clock = make(cfg, creds=None)
    run(r, clock, 5)
    doc = live(cfg)
    assert doc["signed_in"] is False
    assert doc["focus"]["live"] is False and doc["focus"]["traps"] == []
    assert pages.market_url(SHEFFIELD) not in site.loads           # never opened signed out
    assert "no BETFAIR_USERNAME" in read_json(cfg.status_file)["why"]
    assert reader.stopped(cfg)


def test_a_logout_while_reading_signs_in_once_on_the_race_page(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    clicks = sum(1 for a in ctx.actions if a[0] == "click")
    site.signed_in = False
    r.tick()
    assert live(cfg)["focus"]["live"] is False                     # signed out: nothing live at once
    run(r, clock, 5)
    assert sum(1 for a in ctx.actions if a[0] == "click") == clicks + 1
    assert live(cfg)["focus"]["live"] is True
    assert len(signin.sent(cfg.data_dir, clock.wall())) == 2


def test_a_sign_in_that_does_not_take_stops_it_and_says_so(cfg):
    site = Site()
    site.signin_works = False
    r, ctx, site, clock = make(cfg, site)
    run(r, clock, int(signin.SETTLE_S) + 10)
    assert sum(1 for a in ctx.actions if a[0] == "click") == 1      # once per logout
    hold = reader.stopped(cfg)
    assert hold and "did not take" in hold["why"]
    loads = list(site.loads)
    run(r, clock, 30)
    assert site.loads == loads                                      # stopped: nothing more loaded
    assert read_json(cfg.status_file)["state"] == "stopped"


def test_the_sign_in_limit_stops_it(cfg):
    for i in range(signin.MAX_SIGNINS):
        signin.record_sent(cfg.data_dir, 1_800_000_000.0 - 60 * i)
    r, ctx, site, clock = make(cfg)
    run(r, clock, 5)
    assert not any(a[0] == "click" for a in ctx.actions)
    assert "3 sign-ins in 6 h" in reader.stopped(cfg)["why"]


def test_resume_gives_one_more_try(cfg):
    for i in range(signin.MAX_SIGNINS):
        signin.record_sent(cfg.data_dir, 1_800_000_000.0 - 60 * i)
    r, ctx, site, clock = make(cfg)
    run(r, clock, 5)
    assert reader.stopped(cfg)
    reader.resume(cfg)
    run(r, clock, 10)
    assert reader.stopped(cfg) is None and live(cfg)["focus"]["live"] is True


def test_a_challenge_is_never_answered_it_stops(cfg):
    site = Site()
    site.challenge = True
    r, ctx, site, clock = make(cfg, site)
    run(r, clock, 30)
    assert site.loads == [pages.CARD_URL]
    assert not ctx.actions                                          # nothing filled, nothing pressed
    assert "Cloudflare" in reader.stopped(cfg)["why"]
    assert live(cfg)["focus"] is None or live(cfg)["focus"]["live"] is False


def test_a_refused_load_stops_it(cfg):
    site = Site()
    site.status = 403
    r, ctx, site, clock = make(cfg, site)
    run(r, clock, 30)
    assert site.loads == [pages.CARD_URL] and "HTTP 403" in reader.stopped(cfg)["why"]


def test_a_stopped_reader_loads_nothing(cfg):
    reader.stop(cfg, "a person stopped it", Clock().now())
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    assert site.loads == [] and read_json(cfg.status_file)["why"] == "a person stopped it"


def test_an_unseen_race_status_is_not_live_and_says_so(cfg):
    site = Site()
    site.race_status = "OFF"         # DERIVED: a status not yet seen
    r, ctx, site, clock = make(cfg, site)
    run(r, clock, 12)
    doc = live(cfg)
    assert doc["focus"]["live"] is False and "'OFF' not yet seen" in doc["focus"]["why"]
    assert doc["focus"]["traps"] == []


def test_the_race_page_must_be_the_race_in_focus(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    r.race_page.url = pages.market_url(NEWCASTLE)     # the tab ended up on another race
    run(r, clock, 1)
    assert live(cfg)["focus"]["live"] is False


def test_no_race_ahead_closes_the_race_page(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    clock.start = clock.start.replace(hour=22)        # after the last race on the card
    run(r, clock, 2)
    assert r.race_page is None and len(ctx.pages) == 1
    assert live(cfg)["focus"] is None
    assert read_json(cfg.status_file)["state"] == "no races"


def test_loads_are_capped_an_hour(cfg, monkeypatch):
    monkeypatch.setattr(reader, "MAX_LOADS_PER_HOUR", 2)
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    clock.t += (reader.next_race(r.card, clock.now()).off - clock.now()).total_seconds()
    run(r, clock, 10)
    assert len(site.loads) == 2 and "page loads are used" in read_json(cfg.status_file)["why"]


def test_the_password_is_never_written(cfg, caplog):
    caplog.set_level("DEBUG")
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    site.signed_in = False
    site.signin_works = False
    run(r, clock, 40)
    written = "".join(p.read_text() for p in cfg.data_dir.rglob("*") if p.is_file())
    assert CREDS[1] not in written and CREDS[1] not in caplog.text
    assert CREDS[0] not in written


def test_off_unless_switched_on(cfg):
    assert reader.run(cfg.with_overrides(enabled=False)) == 0
    status = json.loads(cfg.status_file.read_text())
    assert status["state"] == "off" and "PUNTMORE_DOGSREADER=1" in status["why"]


@pytest.mark.parametrize("now_hour,want", [(10, SHEFFIELD), (11, NEWCASTLE)])
def test_the_focus_is_the_next_race_to_go_off(now_hour, want):
    card = pages.parse_card(open(pages.__file__.replace("pages.py", "tests/fixtures/card-today-0945.html")).read(),
                            reader.london_day(Clock().now()))
    at = Clock().now().replace(hour=now_hour, minute=1 if now_hour == 11 else 59)
    assert reader.next_race(card.races, at).id == want
