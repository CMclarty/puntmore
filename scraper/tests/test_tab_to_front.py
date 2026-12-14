"""A match page is brought to the front before its market tabs are clicked."""
import types

from scraper import browser, runner
from scraper.runner import Runner


class Page:
    url = "https://www.paddypower.com/football/x/a-v-b-1"

    def __init__(self, fails=False):
        self.calls, self.fails = [], fails

    def bring_to_front(self):
        self.calls.append("front")
        if self.fails:
            raise RuntimeError("target closed")


def test_to_front_never_raises():
    page = Page(fails=True)
    browser.to_front(page)
    assert page.calls == ["front"]


def test_market_tabs_clicked_on_the_tab_in_front(monkeypatch):
    page = Page()
    monkeypatch.setattr(browser, "dismiss_consent", lambda p: p.calls.append("consent"))
    monkeypatch.setattr(browser, "find_tab", lambda p, name: p.calls.append(f"find {name}"))
    monkeypatch.setattr(browser, "visible_tabs", lambda p: [])
    r = Runner.__new__(Runner)
    r.spent, r._inner = {}, []
    r.guard = types.SimpleNamespace(can_load=lambda *a, **k: (True, None))
    r._say = lambda *a: None
    r._snapshot_once = lambda *a: None
    t = types.SimpleNamespace(site="paddypower", name="pp", no_budget=False,
                              matches=types.SimpleNamespace(market_tabs=["Corners"]))
    tab = types.SimpleNamespace(page=page, capture=None, url=page.url, market_tabs={},
                                tabs_said=None, next_clicks=0)
    r._open_market_tabs(t, tab, 1000.0)
    assert page.calls[0] == "front" and "find Corners" in page.calls
    assert tab.market_tabs == {"Corners": "not offered", "Popular": "not offered"}


def test_a_click_round_ends_on_the_home_tab(monkeypatch):
    """6 Dec 2026: a job clicking "Shots" alone left its pages on that tab,
    where Paddy refreshes no keeper price. Popular is clicked last, whatever
    the job lists and wherever it lists it."""
    for listed in (["Shots"], ["Popular", "Shots"], ["Shots", "Popular"]):
        page = Page()
        monkeypatch.setattr(browser, "dismiss_consent", lambda p: None)
        monkeypatch.setattr(browser, "find_tab", lambda p, name: p.calls.append(f"find {name}"))
        monkeypatch.setattr(browser, "visible_tabs", lambda p: [])
        r = Runner.__new__(Runner)
        r.spent, r._inner = {}, []
        r.guard = types.SimpleNamespace(can_load=lambda *a, **k: (True, None))
        r._say = lambda *a: None
        r._snapshot_once = lambda *a: None
        t = types.SimpleNamespace(site="paddypower", name="pp", no_budget=False,
                                  matches=types.SimpleNamespace(market_tabs=listed))
        tab = types.SimpleNamespace(page=page, capture=None, url=page.url, market_tabs={},
                                    tabs_said=None, next_clicks=0)
        r._open_market_tabs(t, tab, 1000.0)
        assert [c for c in page.calls if c.startswith("find")] == ["find Shots", "find Popular"]



def _round_runner(said):
    r = Runner.__new__(Runner)
    r.spent, r._inner = {}, []
    r.guard = types.SimpleNamespace(can_load=lambda *a, **k: (True, None),
                                    record_load=lambda *a, **k: None)
    r._say = lambda name, msg: said.append(msg)
    r._snapshot_once = lambda *a: None
    return r


def test_a_shots_click_with_no_market_list_kept_is_said_not_nothing_new(monkeypatch, tmp_path):
    """A click on Shots whose market list the tab does not hold (it missed
    the pin window, or never came) leaves its prices naming nothing: the
    round says so in the job's status and once in its log, and says
    "nothing new" again once a market list is held (14 Dec 2026)."""
    from scraper.capture import Capture, DiskBudget
    from scraper.sites import SITES

    class _CapPage(Page):
        def on(self, *_):
            pass

    page = _CapPage()
    site = SITES["paddypower"]
    cap = Capture(page, tmp_path, DiskBudget(10), keep_first=site.keep_first, price_poll=site.price_poll)
    brings = {"list": False}

    def click(p, loc):
        if loc == "Shots" and brings["list"]:
            cap._keep("http", "https://apisms.paddypower.com/smspp/event-page/v5?tab=shots",
                      '{"attachments": {"events": {"1": {}}, "markets": {"927.1": {}}}}')
    monkeypatch.setattr(browser, "dismiss_consent", lambda p: None)
    monkeypatch.setattr(browser, "find_tab", lambda p, name: (name, name))
    monkeypatch.setattr(browser, "click", click)
    monkeypatch.setattr(browser, "wait_for_feed", lambda *a, **k: False)
    monkeypatch.setattr(browser, "read_down", lambda p: None)
    said = []
    r = _round_runner(said)
    t = types.SimpleNamespace(site="paddypower", name="pp", no_budget=False,
                              matches=types.SimpleNamespace(market_tabs=["Shots"]))
    tab = types.SimpleNamespace(page=page, capture=cap, url=page.url, market_tabs={},
                                tabs_said=None, next_clicks=0, next_parse=0.0)
    for _ in range(2):
        r._open_market_tabs(t, tab, 1000.0)
        assert tab.market_tabs == {"Shots": runner.NO_MARKET_LIST, "Popular": "clicked, nothing new"}
    assert said == [f"{page.url}: market tabs: Shots {runner.NO_MARKET_LIST}, Popular clicked, nothing new"]
    brings["list"] = True
    r._open_market_tabs(t, tab, 1000.0)
    assert tab.market_tabs == {"Shots": "clicked, nothing new", "Popular": "clicked, nothing new"}
