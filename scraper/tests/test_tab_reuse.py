"""A match tab is not thrown away sooner than its settings say. A page that
goes quiet for `stale_min` is reloaded once; if it is still quiet a
`stale_min` after that reload it is retired (the match is over, or its page
dead). A page that came back to life after that reload is not dead: its next
quiet spell is reloaded once again, not retired - a retired match is not
reopened until the service restarts. No browser: the stand-in pages of
test_pacing.py."""
import random
import time

from scraper import config
from scraper.alerts import Alerts
from scraper.guard import Guard
from scraper.runner import Runner
from scraper.tests.test_pacing import _Ctx  # the stand-in browser

MIN = 60


def _runner(tmp_path):
    t = config.Target(name="pp", site="paddypower", url="https://www.paddypower.com/football/epl",
                      stale_min=20, matches=config.Matches(max_tabs=1), within_h=0)
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "profile", channel=None,
                        alert_webhook=None, healthcheck_url=None, capture_mb=1, targets=[t])
    guard = Guard(tmp_path / "g.sqlite3")
    guard.quiet = (0, 0)
    return Runner(s, _Ctx(), guard, Alerts(tmp_path / "alerts.log", None), tmp_path / "samples")


def _match(r, t0):
    """Ticks until the job's one match tab is open; its key and tab."""
    for i in range(80):
        r.tick(t0 + 15 * i)
        keys = [k for k in r.tabs if ":m:" in k]
        if keys:
            return keys[0], r.tabs[keys[0]]
    raise AssertionError("no match tab opened")


def _hold(r, far):
    """No recycle or relist in the way: only staleness is under test."""
    for tab in r.tabs.values():
        tab.recycle_at = far
        tab.due_at = far


def test_a_page_still_quiet_after_its_stale_reload_is_retired(tmp_path):
    random.seed(4)
    r = _runner(tmp_path)
    t0 = time.time()
    key, tab = _match(r, t0)
    t1 = t0 + 60 * MIN
    _hold(r, t0 + 99_999)
    tab.capture.last_activity = tab.last_load = t1 - 21 * MIN
    r.tick(t1)                                       # quiet 21 min: reloaded once
    assert r.tabs[key] is tab and tab.last_load == t1
    _hold(r, t0 + 99_999)
    tab.capture.last_activity = t1 + 5                # the reload's own traffic, then nothing
    r.tick(t1 + 22 * MIN)
    assert key not in r.tabs                          # retired


def test_a_page_that_came_back_after_its_stale_reload_is_reloaded_again_not_retired(tmp_path):
    random.seed(5)
    r = _runner(tmp_path)
    t0 = time.time()
    key, tab = _match(r, t0)
    t1 = t0 + 60 * MIN
    _hold(r, t0 + 99_999)
    tab.capture.last_activity = tab.last_load = t1 - 21 * MIN
    r.tick(t1)                                       # quiet 21 min: reloaded once
    assert tab.last_load == t1
    _hold(r, t0 + 99_999)
    tab.capture.last_activity = t1 + 120 * MIN        # alive for two hours after that reload
    t2 = t1 + 141 * MIN                               # then quiet 21 min
    r.tick(t2)
    assert r.tabs.get(key) is tab and tab.last_load == t2     # reloaded, not retired


def test_a_matches_timing_edit_keeps_the_open_pages(tmp_path):
    """relist_min and open_gap_min change only when pages are loaded, not
    which pages are open: an edit to them is applied in place (no page
    closed, no load), and a new relist_min redraws each listing's relist
    from its last load. A change to the pages themselves (link_re, listings,
    max_tabs, market_tabs) or to tab_max_hours still reopens the job."""
    import dataclasses
    from scraper.runner import reschedule_only
    random.seed(6)
    r = _runner(tmp_path)
    t0 = time.time()
    key, tab = _match(r, t0)
    t = r.targets[0]
    pages = {k: x.page for k, x in r.tabs.items()}
    listing = r.tabs["pp:list"]
    listing.due_at = t0 + 99_999
    slower = dataclasses.replace(t, matches=dataclasses.replace(t.matches, relist_min=240,
                                                                open_gap_min=10))
    assert reschedule_only(t, slower)
    r.apply_targets([slower])
    assert {k: x.page for k, x in r.tabs.items()} == pages
    assert all(x.target is slower for x in r.tabs.values())
    assert listing.due_at is None                     # redrawn from its last load on the next tick
    for change in ({"link_re": "-vs-"}, {"max_tabs": 2}, {"market_tabs": ("Saves",)}, {"tab_max_hours": 2},
                   {"listings": ("https://www.paddypower.com/football/la-liga",)}):
        assert not reschedule_only(t, dataclasses.replace(t, matches=dataclasses.replace(t.matches, **change)))
    assert not reschedule_only(t, dataclasses.replace(t, matches=None))


def test_shortening_tab_max_hours_reopens_the_job_and_forgets_its_retired_matches(tmp_path):
    """Applied in place, a shorter tab_max_hours (8 -> 2) would retire every
    match tab open longer than that and keep its url off until the next
    restart. It reopens the job instead, as before: the retired list is
    cleared and the matches are opened again."""
    import dataclasses
    random.seed(8)
    r = _runner(tmp_path)
    t0 = time.time()
    key, tab = _match(r, t0)
    t = r.targets[0]
    r.retired.setdefault("pp", __import__("collections").deque()).append("https://x/old-v-gone")
    shorter = dataclasses.replace(t, matches=dataclasses.replace(t.matches, tab_max_hours=2))
    r.apply_targets([shorter])
    assert not r.tabs and "pp" not in r.retired             # reopened; nothing kept off
    t3 = t0 + 3 * 3600
    for i in range(80):
        r.tick(t3 + 15 * i)
    assert key in r.tabs                                     # the same match, opened again
