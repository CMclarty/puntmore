"""The match-page opener says why it does not open a page it has room for,
and a clicked page with none of the job's market tabs offered gives its
clicked slot up (2 Dec 2026: on the live run that morning six clicked pages
were open, fourteen watch pages allowed, and nothing more opened for an hour
with nothing said). Stand-in browser (test_within_hours.py's); market-tab
clicks recorded, never made; no page is loaded."""
import dataclasses
import random
import time

import pytest

from scraper import behaviour, config, runner, schedule
from scraper import targets as T
from scraper.tests.test_within_hours import (PP, _Ctx, _defaults, _m, _msgs, _run, _runner,  # noqa: F401
                                             read)

H = 3600
EVERY = ("Corners", "Cards", "Popular")


@pytest.fixture
def clicks(monkeypatch):
    """url -> rounds; `none` holds the urls whose page offers none of the
    market tabs but Popular (as Serie A's, La Liga's and Ligue 1's did on
    2 Dec 2026)."""
    got: dict = {"none": set(), "blank": set()}

    def fake(self, t, tab, now):
        got[tab.url] = got.get(tab.url, 0) + 1
        tab.market_tabs = {n: ("not offered" if tab.url in got["blank"]
                               or (tab.url in got["none"] and n != "Popular") else "loaded")
                           for n in t.matches.market_tabs}
        tab.next_clicks = schedule.next_clicks_at(now)
    monkeypatch.setattr(runner.Runner, "_click_market_tabs", fake)
    return got


def _job(max_tabs=2, watch_tabs=3, **kw):
    return config.Target(name="pp", site="paddypower", url=PP + "/epl", stale_min=10_000,
                         matches=config.Matches(max_tabs=max_tabs, watch_tabs=watch_tabs, market_tabs=EVERY,
                                                open_gap_min=2, tab_max_hours=24), **kw)


def _kinds(r):
    mine = [(k.split(":m:")[1], tab) for k, tab in r.tabs.items() if ":m:" in k]
    return (sorted(u for u, tab in mine if not tab.watch), sorted(u for u, tab in mine if tab.watch))


def _detail(r, now):
    return r.status(now)["targets"][0]["detail"]


# --- saying why -------------------------------------------------------------------------
def test_no_game_left_to_open_is_said_with_the_links_whose_kickoff_was_not_read(tmp_path, read, clicks):
    """The live fault: the listing's games under a header it did not read have
    no kick-off, so are never opened; the pages it could open are open and
    the opener stopped, saying nothing. Now it says so, once, and why."""
    random.seed(1)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(1), "A1 v B1", t0 + 10 * H), (_m(2), "A2 v B2", None),
                                 (_m(3), "A3 v B3", None), (_m(4), "A4 v B4", t0 + 11 * H)]
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=5)], ctx)
    end = _run(r, t0, 40)
    assert _kinds(r) == ([_m(1)], [_m(4)])
    said = "no game left to open: 2 in the window have a page; 2 match links have no kick-off read"
    assert said in _detail(r, end)
    assert _msgs(tmp_path).count(said) == 1


def test_a_guard_refusal_is_said_with_its_reason_and_keeps_the_gap(tmp_path, read, clicks, monkeypatch):
    random.seed(2)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 12)]
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=9)], ctx)
    end = _run(r, t0, 8)
    assert _kinds(r)[0] == [_m(1)]
    real = r.guard.can_load
    monkeypatch.setattr(r.guard, "can_load", lambda *a, **k: (False, "hourly budget (15) spent"))
    end = _run(r, end, 10)
    said = "match page not opened: hourly budget (15) spent"
    assert said in _detail(r, end) and _msgs(tmp_path).count(said) == 1
    monkeypatch.setattr(r.guard, "can_load", real)
    end = _run(r, end, 10)
    assert said not in _detail(r, end)


def test_the_routine_gap_shows_in_status_but_is_logged_only_when_it_lasts(tmp_path, read, clicks):
    """The open gap and the pacer are the normal pace: shown as the job's
    detail while they hold a page back, written to its log only when one has
    held for OPENER_SAY_S."""
    random.seed(3)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 9)]
    job = _job(max_tabs=1, watch_tabs=7)
    job = dataclasses.replace(job, matches=dataclasses.replace(job.matches, open_gap_min=4))
    r = _runner(tmp_path, [job], ctx)
    seen_gap = False
    now = t0
    for _ in range(4 * 30):
        r.tick(now)
        seen_gap = seen_gap or "next match page after" in _detail(r, now)
        now += 15
    assert seen_gap
    assert not [m for m in _msgs(tmp_path) if m.startswith("next match page after")]


def test_a_pacer_held_for_long_is_written_to_the_log(tmp_path, read, clicks, monkeypatch):
    random.seed(4)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 12)]
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=9)], ctx)
    end = _run(r, t0, 8)
    monkeypatch.setattr(r.pacer, "may_load", lambda site, now: False)
    end = _run(r, end, runner.OPENER_SAY_S / 60 + 8)      # past an open gap (at most 6.4 min) too
    said = "match page waiting for the gap between paddypower loads"
    assert said in _detail(r, end) and _msgs(tmp_path).count(said) == 1


# --- a clicked page with no market tab to click ------------------------------------------
def test_a_clicked_page_with_no_market_tab_offered_becomes_a_watch_page(tmp_path, read, clicks):
    """Its click round found none of Corners and Cards: it is a watch page from
    then on, its clicked slot going to the next game, and it is not promoted
    back while it stays the same page."""
    random.seed(5)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 5)]
    clicks["none"].add(_m(1))
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=3)], ctx)
    end = _run(r, t0, 60)
    assert _kinds(r) == ([_m(2)], [_m(1), _m(3), _m(4)])
    assert clicks[_m(1)] == 1                                    # one round, then left on Popular
    assert f"pp:m:{_m(1)}: no Corners or Cards tab offered - a watch page now" in _msgs(tmp_path)
    assert not r.tabs[f"pp:m:{_m(1)}"].market_tabs


def test_a_page_whose_tab_bar_is_not_drawn_stays_clicked(tmp_path, read, clicks):
    """Every tab "not offered", Popular among them: the bar was not drawn (or
    was covered), not a game without corners and cards. It keeps its slot and
    its next round."""
    random.seed(7)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 3)]
    clicks["blank"].add(_m(1))
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=3)], ctx)
    _run(r, t0, 40)
    assert _kinds(r) == ([_m(1)], [_m(2)]) and clicks[_m(1)] >= 2


def test_with_no_watch_room_a_page_with_no_market_tab_stays_clicked(tmp_path, read, clicks):
    random.seed(6)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 3)]
    clicks["none"].add(_m(1))
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=0)], ctx)
    _run(r, t0, 40)
    assert _kinds(r) == ([_m(1)], []) and clicks[_m(1)] >= 2


def test_a_fresh_page_of_a_given_up_game_may_be_clicked_again(tmp_path, read, clicks):
    """Paddy grows a Corners tab as kick-off nears: once the page is fresh (a
    recycle) the game may take a clicked slot again."""
    random.seed(7)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(1, 3)]
    clicks["none"].add(_m(1))
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=1)], ctx)
    end = _run(r, t0, 30)
    assert _kinds(r) == ([_m(2)], [_m(1)])
    clicks["none"].discard(_m(1))
    ctx.listings[PP + "/epl"][1] = (_m(2), "A2 v B2", end - 60)   # A2 kicks off: its clicked slot frees
    r.tabs[f"pp:m:{_m(1)}"].recycle_at = end                    # and A1's page is due a fresh one
    _run(r, end, 10)
    assert _kinds(r)[0] == [_m(1)]


# --- the limits ----------------------------------------------------------------------------
def test_nine_listings_fit_the_ten_competitions_and_a_tenth_is_refused(tmp_path):
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp", site="paddypower", url=PP + "/epl", matches=config.Matches())])
    nine = [f"https://www.paddypower.com/football/c{i}" for i in range(9)]
    assert len(T.set(path, "pp", listings=nine).matches.listings) == 9
    with pytest.raises(T.TargetsError, match="at most 9"):
        T.set(path, "pp", listings=nine + ["https://www.paddypower.com/football/c9"])


def test_tab_max_hours_has_a_floor_of_an_hour(tmp_path):
    f = tmp_path / "t.toml"
    f.write_text('[[target]]\nname="a"\nsite="paddypower"\nurl="https://www.paddypower.com/football/x"\n'
                 '  [target.matches]\n  tab_max_hours = 0.01\n')
    assert config.load_targets(f)[0].matches.tab_max_hours == 1.0
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp", site="paddypower", url=PP + "/epl", matches=config.Matches())])
    with pytest.raises(T.TargetsError, match="matches.tab_max_hours"):
        T.set(path, "pp", matches={"tab_max_hours": 0.5})
