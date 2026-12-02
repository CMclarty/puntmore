"""The loop, on a fake Chrome serving the real fixtures: two pages at most, sign-in once per logout,
the race in focus read each second, the tab moved at the off, OBSERVE mode by default, and
everything failing closed. Nothing here loads a real page. The signed-in mark is a DERIVED test
mark (`fakes.TEST_MARK`): none is known yet."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from dogsreader import pages, reader, signin
from dogsreader.handoff import read_json
from dogsreader.tests.fakes import NEWCASTLE, SHEFFIELD, TEST_MARK, Clock, Context, Site

CREDS = ("dummy-user", "pw-Not-Real-42")


def make(cfg, site=None, creds=CREDS, *, live=True, mark=TEST_MARK, start=None):
    site = site or Site()
    ctx = Context(site)
    clock = Clock(start) if start else Clock()
    r = reader.Reader(cfg.with_overrides(live=live), ctx, mono=clock.mono, wall=clock.wall, now=clock.now,
                      creds=lambda c: creds, mark=mark)
    return r, ctx, site, clock


def run(r, clock, n):
    for _ in range(n):
        r.tick()
        clock.step()


def live(cfg):
    return read_json(cfg.live_file)


def status(cfg):
    return read_json(cfg.status_file)


def to_off(r, clock):
    clock.t += (reader.next_race(r.card, clock.now()).off - clock.now()).total_seconds()


# ---- live mode, with the test's signed-in mark ---------------------------------------------------

def test_it_signs_in_on_the_card_then_opens_one_race_and_hands_over_its_prices(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    assert site.loads[0] == pages.CARD_URL
    assert ("fill", pages.USER_FIELD, CREDS[0]) in ctx.actions
    assert ("click", pages.SUBMIT_BUTTON) in ctx.actions
    assert site.loads[1] == pages.market_url(SHEFFIELD)     # the race page opens once signed in
    doc = live(cfg)
    assert doc["signed_in"] is True and doc["source"] == "betfair"
    assert doc["focus"]["id"] == SHEFFIELD and doc["focus"]["live"] is True, doc["focus"]["why"]
    assert doc["focus"]["traps"][0] == {"trap": 1, "back": 4.1, "lay": 4.4}
    assert len(doc["card"]) == 102
    assert ctx.most_pages <= 2
    assert status(cfg)["state"] == "reading" and status(cfg)["mode"] == "live"


def test_only_the_card_and_one_race_are_loaded_while_the_page_moves(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 120)                         # two minutes, the same race in focus, prices moving
    assert site.loads == [pages.CARD_URL, pages.market_url(SHEFFIELD)]


def test_at_the_off_the_same_tab_moves_to_the_next_race(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    race_tab = r.race_page
    to_off(r, clock)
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


# ---- F1, F2: signed in means the race page's own signed-in mark ----------------------------------

def test_the_race_page_without_the_signed_in_mark_is_not_live_whatever_the_card_said(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    assert live(cfg)["focus"]["live"] is True
    site.mark_shown = False                    # the race page stops showing the mark
    r.card_login = pages.Login(header=True, marked_in=True)   # the card's older word: still "in"
    run(r, clock, 1)
    doc = live(cfg)
    assert doc["focus"]["live"] is False and doc["signed_in"] is False
    assert "signed-in mark" in doc["focus"]["why"]


def test_a_race_page_that_cannot_be_read_is_not_signed_in(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    r.race_page.evaluate = lambda js, arg: (_ for _ in ()).throw(RuntimeError("hung"))
    run(r, clock, 1)
    assert r._login() is None and live(cfg)["focus"]["live"] is False


def test_signed_out_prices_are_never_handed_over(cfg):
    r, ctx, site, clock = make(cfg, creds=None)
    run(r, clock, 5)
    doc = live(cfg)
    assert doc["signed_in"] is False
    assert doc["focus"]["live"] is False and doc["focus"]["traps"] == []
    assert pages.market_url(SHEFFIELD) not in site.loads           # never opened signed out
    assert "no BETFAIR_USERNAME" in status(cfg)["why"]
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


def test_live_mode_is_refused_while_no_signed_in_mark_is_known(cfg, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(cfg.data_dir))
    assert pages.SIGNED_IN_MARK is None
    assert reader.run(cfg.with_overrides(live=True)) == 1
    assert "no signed-in mark known yet" in status(cfg)["why"] and status(cfg)["state"] == "refused"
    r, *_ = make(cfg, live=True, mark=None)
    assert r.live_mode is False


# ---- F3: the page must be moving -----------------------------------------------------------------

def test_a_page_that_stops_moving_is_not_live_and_is_reloaded_once_a_minute(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    assert live(cfg)["focus"]["live"] is True
    site.moving = False
    run(r, clock, int(reader.STILL_NEAR_S) + 2)  # the off is within 10 minutes: 20 s
    doc = live(cfg)
    assert doc["focus"]["live"] is False and "have not moved" in doc["focus"]["why"]
    loads = site.loads.count(pages.market_url(SHEFFIELD))
    seen_live_after_reload = False
    for _ in range(int(reader.RELOAD_STILL_S)):
        run(r, clock, 1)
        if site.loads.count(pages.market_url(SHEFFIELD)) > loads and live(cfg)["focus"]["live"]:
            seen_live_after_reload = True                              # fresh from the reload
    assert site.loads.count(pages.market_url(SHEFFIELD)) == loads + 1  # one reload in the minute
    assert seen_live_after_reload
    run(r, clock, int(reader.STILL_NEAR_S) + 2)
    assert live(cfg)["focus"]["live"] is False                         # and still again


def test_further_from_the_off_the_page_may_be_still_for_a_minute():
    race = pages.CardRace("1.2", "Sheffield", datetime(2026, 12, 1, 11, 1, tzinfo=timezone.utc))
    assert reader.still_limit(race, race.off - timedelta(minutes=9)) == reader.STILL_NEAR_S
    assert reader.still_limit(race, race.off - timedelta(minutes=11)) == reader.STILL_FAR_S


# ---- F2: OBSERVE mode ----------------------------------------------------------------------------

def test_observe_mode_is_the_default_and_never_live_but_saves_the_pages(cfg):
    r, ctx, site, clock = make(cfg, live=False)
    run(r, clock, 20)
    doc = live(cfg)
    assert doc["focus"]["live"] is False and "OBSERVE" in doc["focus"]["why"] and doc["focus"]["traps"] == []
    st = status(cfg)
    assert st["mode"] == "observe" and st["state"] == "observing"
    saved = sorted(p.name for p in (cfg.data_dir / "saved").iterdir())
    assert any(n.endswith("-signed-in") for n in saved) and any(n.endswith("-race-loaded") for n in saved)
    d = next(p for p in (cfg.data_dir / "saved").iterdir() if p.name.endswith("-race-loaded"))
    assert {"card.html", "race.html", "race.url", "card.url", "screen.png"} <= {p.name for p in d.iterdir()}
    assert "11:01 Sheffield" in (d / "race.html").read_text()


def test_observe_mode_saves_when_the_race_status_changes(cfg):
    site = Site()
    site.race_status = ""
    r, ctx, site, clock = make(cfg, site, live=False)
    run(r, clock, 15)
    site.race_status = "PARADING"
    run(r, clock, 2)
    assert any(p.name.endswith("-status-PARADING") for p in (cfg.data_dir / "saved").iterdir())


def test_observe_saves_are_capped_a_day_and_pruned(cfg, monkeypatch):
    monkeypatch.setattr(reader, "SAVES_PER_DAY", 2)
    site = Site()
    r, ctx, site, clock = make(cfg, site, live=False)
    run(r, clock, 12)
    for status_text in ("PARADING", "APPROACHING", "PARADING"):
        site.race_status = status_text
        run(r, clock, 2)
    assert len(list((cfg.data_dir / "saved").iterdir())) == 2
    reader.prune_saves(cfg, keep=1)
    assert len(list((cfg.data_dir / "saved").iterdir())) == 1


def test_an_unseen_race_status_is_not_live_and_says_so(cfg):
    site = Site()
    site.race_status = "OFF"         # DERIVED: a status not yet seen
    r, ctx, site, clock = make(cfg, site)
    run(r, clock, 12)
    doc = live(cfg)
    assert doc["focus"]["live"] is False and "'OFF' not yet seen" in doc["focus"]["why"]
    assert doc["focus"]["traps"] == []


# ---- F5: a dead Chrome, a closed page, a hung call -------------------------------------------------

def test_a_closed_race_page_is_opened_again_under_the_load_cap(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    r.race_page.close()
    run(r, clock, 8)
    assert site.loads.count(pages.market_url(SHEFFIELD)) == 2 and len(ctx.pages) == 2
    assert live(cfg)["focus"]["live"] is True


def test_a_dead_chrome_makes_every_pass_fail(cfg):
    r, ctx, site, clock = make(cfg)
    run(r, clock, 12)
    site.dead = True
    results = []
    for _ in range(5):
        try:
            results.append(r.tick())
        except Exception:
            results.append(False)
        clock.step()
    assert results == [False] * 5
    assert live(cfg)["focus"]["live"] is False


def test_the_watchdog_ends_a_hung_pass():
    exits = []
    dog = reader.Watchdog(hang_s=10, exit=exits.append)
    dog.begin()
    assert dog.poll(now=dog.started + 5) is False
    assert dog.poll(now=dog.started + 11) is True and exits == [3]
    dog.end()
    assert dog.poll(now=1e12) is False


def test_the_reader_refuses_any_display_but_the_scrapers_screen(tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path), "DISPLAY": ":7"}
    assert "not running" in reader.screen_problem(env)
    (tmp_path / reader.SCREEN_ENV).write_text("DISPLAY=:7\n")
    assert reader.screen_problem(env) is None
    assert "not the Scraper's screen" in reader.screen_problem({**env, "DISPLAY": ":0"})
    assert "WAYLAND_DISPLAY" in reader.screen_problem({**env, "WAYLAND_DISPLAY": "wayland-1"})


def test_run_refuses_on_the_desktop(cfg, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":0")
    assert reader.run(cfg) == 1
    assert "Scraper's screen" in status(cfg)["why"]


# ---- F7: a new day ---------------------------------------------------------------------------------

def test_after_midnight_a_failed_card_reload_leaves_no_card(cfg):
    start = datetime(2026, 12, 1, 23, 59, 30, tzinfo=timezone.utc)
    r, ctx, site, clock = make(cfg, start=start)
    r.tick()                                   # yesterday's card loaded at 23:59:30
    assert r.card and r.card_day.isoformat() == "2026-12-01"
    site.status = 500                          # the reload after midnight fails
    ctx.pages[0].goto = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("net::ERR"))
    clock.step(60)                             # 00:00:30 on 2 Dec
    run(r, clock, 3)
    assert r.card == [] and live(cfg)["card"] == [] and live(cfg)["focus"] is None


def test_a_card_page_is_dated_by_the_day_it_was_loaded(cfg):
    start = datetime(2026, 12, 1, 23, 59, 30, tzinfo=timezone.utc)
    r, ctx, site, clock = make(cfg, start=start)
    r.tick()
    assert all(x.off.date().isoformat() == "2026-12-01" for x in r.card)


# ---- stops ---------------------------------------------------------------------------------------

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
    assert status(cfg)["state"] == "stopped"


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
    run(r, clock, 12)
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
    assert site.loads == [] and status(cfg)["why"] == "a person stopped it"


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
    assert status(cfg)["state"] == "no races"


def test_loads_are_capped_an_hour(cfg, monkeypatch):
    monkeypatch.setattr(reader, "MAX_LOADS_PER_HOUR", 2)
    r, ctx, site, clock = make(cfg)
    run(r, clock, 10)
    to_off(r, clock)
    run(r, clock, 10)
    assert len(site.loads) == 2 and "page loads are used" in status(cfg)["why"]


def test_the_password_is_never_written(cfg, caplog):
    caplog.set_level("DEBUG")
    r, ctx, site, clock = make(cfg, live=False)
    run(r, clock, 12)
    site.signed_in = False
    site.signin_works = False
    run(r, clock, 40)
    written = "".join(p.read_text(errors="replace") for p in cfg.data_dir.rglob("*") if p.is_file())
    assert CREDS[1] not in written and CREDS[1] not in caplog.text
    assert CREDS[0] not in written


def test_off_unless_switched_on(cfg):
    assert reader.run(cfg.with_overrides(enabled=False)) == 0
    st = json.loads(cfg.status_file.read_text())
    assert st["state"] == "off" and "PUNTMORE_DOGSREADER=1" in st["why"]


@pytest.mark.parametrize("now_hour,want", [(10, SHEFFIELD), (11, NEWCASTLE)])
def test_the_focus_is_the_next_race_to_go_off(now_hour, want):
    card = pages.parse_card(open(pages.__file__.replace("pages.py", "tests/fixtures/card-today-0945.html")).read(),
                            reader.london_day(Clock().now()))
    at = Clock().now().replace(hour=now_hour, minute=1 if now_hour == 11 else 59)
    assert reader.next_race(card.races, at).id == want


def test_as_shipped_it_observes_signs_in_and_reads_but_hands_over_nothing(cfg):
    """No signed-in mark known, live not asked for: the first run on the box."""
    site = Site()
    site.mark_shown = False
    r, ctx, site, clock = make(cfg, site, live=False, mark=None)
    run(r, clock, 15)
    assert ("click", pages.SUBMIT_BUTTON) in ctx.actions
    assert site.loads == [pages.CARD_URL, pages.market_url(SHEFFIELD)]
    doc = live(cfg)
    assert doc["signed_in"] is False and doc["focus"]["live"] is False and doc["focus"]["traps"] == []
    assert "OBSERVE" in doc["focus"]["why"]
    st = status(cfg)
    assert st["mode"] == "observe" and st["looks_signed_in"] is True and st["signed_in"] is None
    assert st["saves_today"] >= 2


def test_observe_mode_saves_the_race_at_its_off_before_moving_on(cfg):
    r, ctx, site, clock = make(cfg, live=False)
    run(r, clock, 12)
    to_off(r, clock)
    run(r, clock, 8)
    at_off = [p for p in (cfg.data_dir / "saved").iterdir() if p.name.endswith("-at-off")]
    assert len(at_off) == 1 and "market/" + SHEFFIELD in (at_off[0] / "race.url").read_text()
