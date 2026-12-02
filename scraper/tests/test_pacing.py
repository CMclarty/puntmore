"""Pacing, with a stand-in browser: what one person with a few tabs open
would do - no burst at startup, loads spaced, timed reloads jittered."""
import random
import time

from scraper import behaviour, config, runner
from scraper.alerts import Alerts
from scraper.guard import Guard
from scraper.runner import Runner


class _Nothing:
    """Any attribute, any call: answers with itself; counts as zero/empty."""
    status = 200
    url = "http://127.0.0.1/x"

    def __getattr__(self, name):
        return _Nothing()

    def __call__(self, *a, **k):
        return _Nothing()

    def __getitem__(self, key):         # a CDP answer too (capture.py's session)
        return _Nothing()

    def count(self):
        return 0

    def title(self):
        return "Page"

    def bounding_box(self):
        return None


class _Page(_Nothing):
    def __init__(self, links):
        self.links = links

    def eval_on_selector_all(self, *a):
        return self.links


class _Ctx:
    def __init__(self):
        self.n = 0

    def new_page(self):
        self.n += 1
        return _Page([f"https://www.paddypower.com/football/x/a{i}-v-b{i}" for i in range(9)])


def _runner(tmp_path, targets):
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "profile", channel=None,
                        alert_webhook=None, healthcheck_url=None, capture_mb=1, targets=targets)
    guard = Guard(tmp_path / "g.sqlite3")
    guard.quiet = (0, 0)
    return Runner(s, _Ctx(), guard, Alerts(tmp_path / "alerts.log", None), tmp_path / "samples")


def _loads(r):
    return r.guard.db.execute("SELECT site, ts FROM loads ORDER BY ts").fetchall()


def _league(name):
    # within_h=0: no window, so the stand-in listing's links open as they
    # always did (the window is test_within_hours.py's)
    return config.Target(name=name, site="paddypower", stale_min=10_000,
                         url=f"https://www.paddypower.com/football/{name}",
                         matches=config.Matches(max_tabs=3, open_gap_min=4), within_h=0)


def test_startup_is_staggered_and_loads_are_spaced(tmp_path):
    random.seed(1)
    bb = config.Target(name="bb", site="bookiebashing", url="https://www.bookiebashing.net/s",
                       every_min=10, stale_min=10_000)
    r = _runner(tmp_path, [_league("epl"), _league("champ"), _league("liga"), bb])
    t0 = time.time()
    r.tick(t0)
    assert len(_loads(r)) == 1                          # one page on the first tick, not four
    for i in range(1, 4 * 60 * 4):                      # 4 hours of 15 s ticks
        r.tick(t0 + 15 * i)
    loads = _loads(r)
    gaps = [b[1] - a[1] for a, b in zip(loads, loads[1:])]
    assert min(gaps) >= 20                              # never two loads at once
    pp = [ts for site, ts in loads if site == "paddypower"]
    assert min(b - a for a, b in zip(pp, pp[1:])) >= behaviour.get("paddypower.load_gap_s")
    for h in range(4):                                  # and the hourly ceiling holds
        assert sum(1 for ts in pp if t0 + 3600 * h <= ts < t0 + 3600 * (h + 1)) <= 15
    # 3 listings + 9 match tabs open in the end, none of them in a burst
    assert sum(1 for k in r.tabs if ":m:" in k) == 9


def test_timed_reloads_are_jittered_around_the_interval(tmp_path):
    """every_min=10 reloads about every 10 min (+-35%), not at the low end
    of the jitter every time."""
    random.seed(2)
    bb = config.Target(name="bb", site="bookiebashing", url="https://www.bookiebashing.net/s",
                       every_min=10, stale_min=10_000)
    r = _runner(tmp_path, [bb])
    t0 = time.time()
    for i in range(6 * 60 * 4):                         # 6 hours
        r.tick(t0 + 15 * i)
    ts = [t for _, t in _loads(r)]
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    assert min(gaps) >= 0.75 * 600 - 15 and max(gaps) <= 1.35 * 600 + 15
    assert 9 * 60 < sum(gaps) / len(gaps) < 11.5 * 60


def test_a_kept_open_tab_gets_a_fresh_page_every_so_often(tmp_path):
    """A tab nothing reloads still has its page swapped for a fresh one about
    `recycle.hours` (Playwright frees a page's requests only on close), and
    the old page is closed - not reloaded in place."""
    random.seed(3)
    bb = config.Target(name="bb", site="bookiebashing", url="https://www.bookiebashing.net/s",
                       stale_min=10_000)
    r = _runner(tmp_path, [bb])
    t0 = time.time()
    pages = []
    recycle_h = behaviour.get("recycle.hours")
    hours = 5 * recycle_h
    for i in range(int(hours * 3600 / 15)):
        r.tick(t0 + 15 * i)
        page = r.tabs["bb"].page
        if not pages or pages[-1] is not page:
            pages.append(page)
    assert 4 <= len(pages) <= 7                         # first page + one about every recycle_h
    assert r.ctx.n == len(pages)                        # each a new page, none reloaded
    ts = [t for _, t in _loads(r)]
    assert min(b - a for a, b in zip(ts, ts[1:])) >= 0.85 * recycle_h * 3600 - 15


def test_a_crashed_page_is_replaced_on_the_next_tick(tmp_path):
    bb = config.Target(name="bb", site="bookiebashing", url="https://www.bookiebashing.net/s",
                       stale_min=10_000)
    r = _runner(tmp_path, [bb])
    t0 = time.time()
    r.tick(t0)
    first = r.tabs["bb"].page
    r.tabs["bb"].crashed = True                         # what page.on("crash") sets
    for i in range(1, 8):                               # past the load spacing
        r.tick(t0 + 15 * i)
    assert r.tabs["bb"].page is not first
    assert not r.tabs["bb"].crashed


def test_a_parse_of_a_price_target_drops_one_prices_file_for_the_hub(tmp_path, monkeypatch):
    """Runner._parse, driven with a stand-in page and a stub parser, hands a price target's rows to
    the price sink: one `scraper_prices` file in hub/prices/, nothing sent anywhere else."""
    import json
    rows = [{"home": "Chelsea", "away": "Man Utd", "kickoff": "2026-11-08T16:30:00Z", "market": "most_corners",
             "home_price": 1.5333, "tie_price": 9.0, "away_price": 2.375}]
    monkeypatch.setattr(runner, "PARSERS", {"pp_most": lambda page, capture: rows})
    t = config._target({"name": "pp-epl-most", "site": "paddypower", "parser": "pp_most",
                        "url": "https://www.paddypower.com/football/english-premier-league",
                        "post": "/api/paddy/most-prices"})
    r = _runner(tmp_path, [t])
    now = time.time()
    r._parse(runner.Tab(t, t.url, _Page([]), None), now, force=True)
    (f,) = (tmp_path / "hub" / "prices").glob("*.json")
    body = json.loads(f.read_text())["body"]
    assert body["route"] == "/api/paddy/most-prices" and body["rows"] == rows and body["at"] == now
    assert r.rows_posted["pp-epl-most"] == 1
    assert not list((tmp_path / "hub" / "tips").glob("*.json"))
