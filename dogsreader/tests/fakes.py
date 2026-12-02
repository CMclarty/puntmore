"""A fake Chrome context for the loop's tests: pages that serve the real fixtures, record every
load, fill and click, and never touch a network."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dogsreader import pages
from dogsreader.tests.conftest import fixture, without_signed_out_marks

SHEFFIELD = "1.266268675"      # 11:01 Sheffield, the first race on the saved card
NEWCASTLE = "1.266282088"      # 11:09 Newcastle, the second
T0 = datetime(2026, 12, 1, 10, 58, 0, tzinfo=timezone.utc)


class Resp:
    def __init__(self, status=200):
        self.status = status


class Site:
    """What Betfair serves the fake: the saved card, and race pages made from the saved one."""

    def __init__(self):
        self.signed_in = False
        self.status = 200
        self.challenge = False
        self.signin_works = True
        self.race_status = "APPROACHING"
        self.loads: list[str] = []

    def html(self, url: str) -> str:
        if url == pages.CARD_URL:
            html = fixture("card-today-0945.html")
        else:
            market = pages.market_in(url)
            html = fixture("race-1101-sheffield-approaching.html").replace(">APPROACHING</span>",
                                                                          f">{self.race_status}</span>")
            if market == NEWCASTLE:
                # DERIVED: the saved Sheffield page standing in for Newcastle's next race.
                html = html.replace("11:01 Sheffield", "11:09 Newcastle")
        return without_signed_out_marks(html) if self.signed_in else html


class Locator:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel

    @property
    def first(self):
        return self

    def count(self):
        if self.sel.startswith(("#challenge-form", "iframe[src*='challenges")):
            return 1 if self.page.site.challenge else 0
        return 1 if (self.sel in (pages.USER_FIELD, pages.PASSWORD_FIELD, pages.SUBMIT_BUTTON)
                     and not self.page.site.signed_in) else 0

    def fill(self, value, timeout=None):
        self.page.ctx.actions.append(("fill", self.sel, value))

    def click(self, timeout=None):
        self.page.ctx.actions.append(("click", self.sel))
        if self.sel == pages.SUBMIT_BUTTON and self.page.site.signin_works:
            self.page.site.signed_in = True


class Page:
    def __init__(self, ctx):
        self.ctx, self.site = ctx, ctx.site
        self.url = "about:blank"
        self.closed = False

    def goto(self, url, wait_until=None, timeout=None):
        self.site.loads.append(url)
        self.url = url
        return Resp(self.site.status)

    def evaluate(self, js, content):
        assert js == pages.EXTRACT_JS
        if self.url == "about:blank":
            return {"html": "", "url": self.url}
        return {"html": self.site.html(self.url), "url": self.url}

    def title(self):
        return "Just a moment..." if self.site.challenge else "Betfair"

    def locator(self, sel):
        return Locator(self, sel)

    def route(self, match, handler):
        self.ctx.actions.append(("route",))

    def unroute(self, match, handler=None):
        self.ctx.actions.append(("unroute",))

    def wait_for_timeout(self, ms):
        pass

    def close(self):
        self.closed = True
        self.ctx.pages.remove(self)


class Context:
    def __init__(self, site: Site):
        self.site = site
        self.pages: list[Page] = [Page(self)]     # a persistent context opens with one page
        self.actions: list[tuple] = []
        self.most_pages = 1

    def new_page(self):
        p = Page(self)
        self.pages.append(p)
        self.most_pages = max(self.most_pages, len(self.pages))
        return p


class Clock:
    def __init__(self, start: datetime = T0):
        self.t = 0.0
        self.start = start

    def mono(self):
        return self.t

    def wall(self):
        return 1_800_000_000.0 + self.t

    def now(self):
        return self.start + timedelta(seconds=self.t)

    def step(self, s=1.0):
        self.t += s
