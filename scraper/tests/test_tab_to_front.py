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


def test_a_click_round_is_read_in_the_same_tick(monkeypatch):
    """14 Dec 2026: the Shots prices a round brings are the only fresh team
    SOT prices until the next round, so the page is read in this tick's read
    pass, not up to PARSE_EVERY_S later."""
    page = Page()
    monkeypatch.setattr(browser, "dismiss_consent", lambda p: None)
    monkeypatch.setattr(browser, "find_tab", lambda p, name: None)
    monkeypatch.setattr(browser, "visible_tabs", lambda p: [])
    r = Runner.__new__(Runner)
    r.spent, r._inner = {}, []
    r.guard = types.SimpleNamespace(can_load=lambda *a, **k: (True, None))
    r._say = lambda *a: None
    r._snapshot_once = lambda *a: None
    t = types.SimpleNamespace(site="paddypower", name="pp", no_budget=False,
                              matches=types.SimpleNamespace(market_tabs=["Shots"]))
    tab = types.SimpleNamespace(page=page, capture=None, url=page.url, market_tabs={},
                                tabs_said=None, next_clicks=0, next_parse=1000.0 + runner.PARSE_EVERY_S)
    r._open_market_tabs(t, tab, 1000.0)
    assert tab.next_parse == 0.0
