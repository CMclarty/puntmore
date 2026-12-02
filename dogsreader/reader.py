"""The Betfair reader's loop: two pages at most, one race read once a second.

The card page (`pages.CARD_URL`, the greyhound page's schedule) is loaded at start, every
`CARD_RELOAD_S` and on a new London day, and its DOM read every `CARD_READ_EVERY_S` (a DOM read is
no request). The race in focus is always the next race on the card to go off, by its scheduled off
time to the second: the Hub's rule (`hub/puntmore_hub/dogslive/source.py`, `focus`) and the page's,
so all three agree. ONE race page is open, the race in focus; its DOM is read once a second; at the
off the same tab is sent to the next race. Nothing else is loaded, and nothing on either page is
clicked except the sign-in form's "Log In" (`signin.py`): no price, no betslip, no tab, no cookie
banner.

It reads the race page only once signed in (the card page decides, or the race page once open), and
never hands over a price read signed out. A challenge or refusal (`scraper.browser.blocked`: HTTP
403/429, a Cloudflare check), a failed sign-in, the sign-in limit or no login in .env stops it:
nothing more is loaded or pressed, nothing is live, its status says why, the pages stay as they are
for a person to look at on the screen, and `python -m dogsreader resume` starts it again.

Loads are spaced (`LOAD_GAP_S`), capped (`MAX_LOADS_PER_HOUR`), and a load that fails waits
`RETRY_LOAD_S`. A busy evening of three tracks is about 15 race pages an hour plus 4 card loads.
"""
from __future__ import annotations

import logging
import signal
import time
from collections import deque
from datetime import date, datetime, timezone
from typing import Callable, Optional

from scraper import browser

from . import config, pages, signin
from .handoff import iso, live_doc, read_json, write_json
from .pages import Card, CardRace, RaceRead

log = logging.getLogger("dogsreader")

READ_EVERY_S = 1.0           # the race page's DOM
CARD_READ_EVERY_S = 30.0     # the card page's DOM
CARD_RELOAD_S = 900.0        # the card page itself: every 15 minutes, and on a new day
LOAD_GAP_S = 5.0             # between any two loads
MAX_LOADS_PER_HOUR = 40      # a brake, far above the ~20 an hour a busy evening needs
RETRY_LOAD_S = 60.0          # after a load that failed
BLOCK_CHECK_EVERY_S = 5.0    # the race page's challenge check
LOAD_TIMEOUT_MS = 30_000
STOP_FILE = "stopped.json"   # {"why": ..., "at": ...}: present = stopped until `resume`


def london_day(now: datetime) -> date:
    return now.astimezone(pages.LONDON).date()


def next_race(card: list[CardRace], now: datetime) -> Optional[CardRace]:
    """The race in focus: the next on the card to go off (gone at its off, to the second)."""
    ahead = [r for r in card if now < r.off]
    return min(ahead, key=lambda r: (r.off, r.track, r.id)) if ahead else None


# ---- stopped until a person says so --------------------------------------------------------------

def stopped(cfg: config.Settings) -> Optional[dict]:
    return read_json(cfg.data_dir / STOP_FILE)


def stop(cfg: config.Settings, why: str, now: datetime) -> None:
    log.warning("stopped: %s (python -m dogsreader resume starts it again)", why)
    write_json(cfg.data_dir / STOP_FILE, {"why": why, "at": iso(now)})


def resume(cfg: config.Settings) -> Optional[dict]:
    """End a stop and forget the sign-ins sent (one more try at once). Returns the stop ended."""
    was = stopped(cfg)
    (cfg.data_dir / STOP_FILE).unlink(missing_ok=True)
    signin.forget(cfg.data_dir)
    return was


# ---- the loop ------------------------------------------------------------------------------------

class Reader:
    """One pass a second (`tick`). `ctx` is a Playwright persistent context, or the tests' fake."""

    def __init__(self, cfg: config.Settings, ctx, *,
                 mono: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 creds: Callable[[config.Settings], Optional[tuple[str, str]]] = config.credentials):
        self.cfg, self.ctx = cfg, ctx
        self.mono, self.wall, self.now, self.creds = mono, wall, now, creds
        self.card_page = None
        self.race_page = None
        self.card: list[CardRace] = []
        self.card_why: Optional[str] = None
        self.card_tab = ""
        self.card_day: Optional[date] = None
        self.card_loaded_at: Optional[float] = None
        self.card_read_at: Optional[datetime] = None
        self.card_next_read = float("-inf")
        self.card_signed_in: Optional[bool] = None
        self.race_for: Optional[str] = None
        self.read: Optional[RaceRead] = None
        self.read_at: Optional[datetime] = None
        self.read_why: Optional[str] = None
        self.race_signed_in: Optional[bool] = None
        self.traps_since: Optional[datetime] = None
        self.next_block_check = float("-inf")
        self.loads: deque[float] = deque()
        self.last_load = float("-inf")
        self.retry_at = float("-inf")
        self.pressed_at: Optional[float] = None
        self.tried_this_logout = False
        self.state = "starting"
        self.why: Optional[str] = None

    # -- pages and loads --

    def _tidy(self) -> None:
        """At most our two pages: anything else the context holds (a pop-up) is closed."""
        mine = [p for p in (self.card_page, self.race_page) if p is not None]
        for p in list(self.ctx.pages):
            if not any(p is m for m in mine):
                if self.card_page is None:
                    self.card_page = p
                    mine.append(p)
                    continue
                try:
                    p.close()
                except Exception:
                    pass

    def _load(self, page, url: str, what: str) -> bool:
        m = self.mono()
        if not url.startswith(pages.BASE):
            self.why = f"refused to load {what}: not a Betfair Exchange page"
            return False
        if m < self.retry_at:
            self.why = f"waiting {self.retry_at - m:.0f} s to retry a failed load"
            return False
        if m - self.last_load < LOAD_GAP_S:
            return False
        while self.loads and m - self.loads[0] >= 3600:
            self.loads.popleft()
        if len(self.loads) >= MAX_LOADS_PER_HOUR:
            self.why = f"the hour's {MAX_LOADS_PER_HOUR} page loads are used; waiting"
            return False
        self.loads.append(m)
        self.last_load = m
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
        except Exception as exc:
            self.retry_at = m + RETRY_LOAD_S
            self.why = f"loading {what} failed ({exc.__class__.__name__}); trying again in {RETRY_LOAD_S:.0f} s"
            log.warning(self.why)
            return False
        why = browser.blocked(page, getattr(resp, "status", None))
        if why:
            stop(self.cfg, f"{what}: {why} (a challenge or refusal is never answered)", self.now())
            return False
        log.info("loaded %s", what)
        return True

    def _extract(self, page, content: list[str]) -> Optional[tuple[str, str]]:
        try:
            got = page.evaluate(pages.EXTRACT_JS, content)
        except Exception:
            return None
        if not isinstance(got, dict):
            return None
        return str(got.get("html") or ""), str(got.get("url") or "")

    # -- one pass --

    def tick(self) -> None:
        now = self.now()
        self.why = None
        if stopped(self.cfg):
            self._stopped_pass(now)
            return
        self._tidy()
        if self.card_page is None:
            self.card_page = self.ctx.new_page()
        self._card_pass(now)
        if stopped(self.cfg):
            self._stopped_pass(now)
            return
        focus = next_race(self.card, now)
        if focus is None:
            self._close_race()
            self.state = "no races"
            self.why = self.why or self.card_why or "no race ahead on today's card"
            self._write(now, None)
            return
        if not self._signed_in_pass(now):
            self._write(now, focus)
            return
        self._race_pass(now, focus)
        if stopped(self.cfg):
            self._stopped_pass(now)
            return
        self._write(now, focus)

    def _stopped_pass(self, now: datetime) -> None:
        hold = stopped(self.cfg) or {}
        self.state, self.why = "stopped", hold.get("why") or "stopped"
        self.pressed_at, self.tried_this_logout = None, False
        self._write(now, next_race(self.card, now), force_not_live=True)

    def _card_pass(self, now: datetime) -> None:
        m = self.mono()
        due = (self.card_loaded_at is None or m - self.card_loaded_at >= CARD_RELOAD_S
               or self.card_day != london_day(now))
        if due and self.pressed_at is None:
            self.state = "loading"
            if self._load(self.card_page, pages.CARD_URL, "the greyhound card"):
                self.card_loaded_at, self.card_day = m, london_day(now)
                self.card_next_read = float("-inf")
        if self.card_loaded_at is None or m < self.card_next_read:
            return
        self.card_next_read = m + CARD_READ_EVERY_S
        got = self._extract(self.card_page, pages.CARD_CONTENT)
        if got is None:
            self.card_why = "the card page could not be read this time"
            return
        card: Card = pages.parse_card(got[0], london_day(now))
        self.card_signed_in = card.signed_in
        if card.why:
            self.card_why = card.why
            if self.card_read_at is None or self.card_day != london_day(now):
                self.card = []          # never yesterday's card for today
            return
        self.card, self.card_why, self.card_tab, self.card_read_at = card.races, None, card.tab, now
        if self.race_page is None:
            self._check_block(self.card_page, "the greyhound card")

    def _signed_in(self) -> Optional[bool]:
        """The race page's word once it has been read, else the card page's."""
        if self.race_page is not None and self.race_signed_in is not None:
            return self.race_signed_in
        return self.card_signed_in

    def _signed_in_pass(self, now: datetime) -> bool:
        """True when signed in. Otherwise signs in when it may (once per logout) and says why not."""
        state = self._signed_in()
        if state is True:
            if self.pressed_at is not None:
                log.info("signed in")
            self.pressed_at, self.tried_this_logout = None, False
            return True
        if state is None:
            self.state = "not live"
            self.why = ("cannot tell whether signed in: the page shows neither the sign-in form "
                        "nor its header" if self.card_loaded_at is not None else self.why or "starting")
            return False
        self.state = "signing in"
        if self.pressed_at is not None:
            if self.mono() - self.pressed_at < signin.SETTLE_S:
                self.why = "signed out: waiting for the sign-in to take"
                self._reread_after_signin()
                return False
            stop(self.cfg, f"the sign-in did not take: still signed out {signin.SETTLE_S:.0f} s after "
                           "Log In was pressed", now)
            return False
        if self.tried_this_logout:
            stop(self.cfg, "signed out again straight after a sign-in", now)
            return False
        creds = self.creds(self.cfg)
        if creds is None:
            stop(self.cfg, "signed out and no BETFAIR_USERNAME / BETFAIR_PASSWORD in dogsreader/.env", now)
            return False
        if not signin.allowed(self.cfg.data_dir, self.wall()):
            stop(self.cfg, f"signed out and {signin.MAX_SIGNINS} sign-ins in {signin.WINDOW_H} h are used", now)
            return False
        if not signin.record_sent(self.cfg.data_dir, self.wall()):
            stop(self.cfg, "could not write down the sign-in before sending it, so it was not sent", now)
            return False
        page = self.race_page if self.race_page is not None else self.card_page
        self.tried_this_logout = True
        log.info("signed out: signing in on the %s page", "race" if page is self.race_page else "card")
        why = signin.attempt(page, creds)
        if why:
            stop(self.cfg, f"the sign-in failed: {why}", now)
            return False
        self.pressed_at = self.mono()
        self.why = "signed out: Log In pressed, waiting for it to take"
        return False

    def _reread_after_signin(self) -> None:
        """While a sign-in settles, read the page it was sent from again (no request)."""
        if self.race_page is not None:
            got = self._extract(self.race_page, pages.RACE_CONTENT)
            if got is not None:
                self.race_signed_in = pages.parse_race(got[0]).signed_in
        else:
            self.card_next_read = float("-inf")
            self._card_pass(self.now())

    def _close_race(self) -> None:
        if self.race_page is not None:
            try:
                self.race_page.close()
            except Exception:
                pass
        self.race_page, self.race_for, self.read, self.read_at = None, None, None, None
        self.race_signed_in = None

    def _check_block(self, page, what: str) -> bool:
        why = browser.blocked(page)
        if why:
            stop(self.cfg, f"{what}: {why} (a challenge is never answered)", self.now())
            return True
        return False

    def _race_pass(self, now: datetime, focus: CardRace) -> None:
        if self.race_for != focus.id:
            if self.race_page is None:
                self.race_page = self.ctx.new_page()
            self.state = "loading"
            self.read, self.read_at, self.traps_since = None, None, None
            if not self._load(self.race_page, focus.url, f"race {focus.id} ({focus.track})"):
                self.why = self.why or f"waiting to open {focus.track}'s race"
                return
            self.race_for = focus.id
            self.next_block_check = self.mono() + BLOCK_CHECK_EVERY_S
        if self.mono() >= self.next_block_check:
            self.next_block_check = self.mono() + BLOCK_CHECK_EVERY_S
            if self._check_block(self.race_page, f"race {focus.id}"):
                return
        got = self._extract(self.race_page, pages.RACE_CONTENT)
        self.state = "reading"
        if got is None:
            self.read_why = "the race page could not be read this second"
            self.read = None
            return
        html, url = got
        read = pages.parse_race(html)
        self.race_signed_in = read.signed_in
        if pages.market_in(url) != focus.id:
            read.why, read.traps = "the race tab is not on the race in focus", {}
        elif read.ok and not pages.venue_matches(read, focus):
            read.why, read.traps = f"the page names {read.venue!r}, not the card's race", {}
        if self.read is None or read.traps != self.read.traps:
            self.traps_since = now
        self.read, self.read_at, self.read_why = read, now, read.why

    # -- the files --

    def _live_why(self, focus: Optional[CardRace], force_not_live: bool) -> Optional[str]:
        if force_not_live:
            return self.why or "stopped"
        if focus is None:
            return None
        if self._signed_in() is not True:
            return self.why or "not signed in"
        if self.race_for != focus.id or self.read is None:
            return self.why or self.read_why or "the race page is not open yet"
        return self.read.why

    def _write(self, now: datetime, focus: Optional[CardRace], force_not_live: bool = False) -> None:
        why = self._live_why(focus, force_not_live)
        signed = self._signed_in() is True
        read = self.read if (focus is not None and self.race_for == focus.id) else None
        doc = live_doc(now, signed_in=signed, card=self.card, card_read_at=self.card_read_at,
                       focus=focus, read=read, read_at=self.read_at if read else None, why=why)
        live = bool(doc["focus"] and doc["focus"]["live"])
        if not live and self.state == "reading":
            self.state = "not live"
        self.why = None if live else (self.why or why)
        try:
            write_json(self.cfg.live_file, doc)
            write_json(self.cfg.status_file, self.status_doc(now, focus, live))
        except OSError as exc:
            log.warning("could not write %s: %s", self.cfg.data_dir, exc)

    def status_doc(self, now: datetime, focus: Optional[CardRace], live: bool) -> dict:
        m = self.mono()
        while self.loads and m - self.loads[0] >= 3600:
            self.loads.popleft()
        return {
            "at": iso(now), "state": self.state, "live": live, "why": self.why,
            "signed_in": self._signed_in(),
            "focus": None if focus is None else {"id": focus.id, "track": focus.track,
                                                 "off": iso(focus.off), "url": focus.url},
            "last_read_at": iso(self.read_at),
            "prices_unchanged_since": iso(self.traps_since),
            "status_on_page": self.read.status if self.read is not None else None,
            "non_runners": list(self.read.non_runners) if self.read is not None else [],
            "card": {"races": len(self.card), "ahead": sum(1 for r in self.card if now < r.off),
                     "tab": self.card_tab, "read_at": iso(self.card_read_at), "why": self.card_why},
            "pages_open": sum(1 for p in (self.card_page, self.race_page) if p is not None),
            "loads_last_hour": len(self.loads),
            "signins_in_window": len(signin.sent(self.cfg.data_dir, self.wall())),
            "signin_limit": f"{signin.MAX_SIGNINS} in {signin.WINDOW_H} h",
        }


# ---- the service ---------------------------------------------------------------------------------

def write_off_status(cfg: config.Settings, why: str) -> None:
    try:
        write_json(cfg.status_file, {"at": iso(datetime.now(timezone.utc)), "state": "off", "live": False,
                                     "why": why, "signed_in": None, "focus": None, "last_read_at": None})
    except OSError:
        pass


def run(cfg: config.Settings, *, passes: Optional[int] = None) -> int:
    """`python -m dogsreader run`: 0 when switched off (said), else reads until stopped by systemd."""
    if not cfg.enabled:
        why = "the Betfair reader is off; PUNTMORE_DOGSREADER=1 in dogsreader/.env turns it on"
        log.info(why)
        write_off_status(cfg, why)
        return 0
    browser.need_display(False)
    from playwright.sync_api import sync_playwright   # only here: the tests never start a browser

    cfg.profile_dir.mkdir(parents=True, exist_ok=True)
    kw = browser.launch_options(headless=False, environ=config.chrome_env())

    def _term(signum, frame):            # systemd's stop: close Chrome and its profile cleanly
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _term)
    done = 0
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(cfg.profile_dir), executable_path=cfg.chrome_path, **kw)
        try:
            reader = Reader(cfg, ctx)
            log.info("Betfair reader running: card %s, one race page, read every %.0f s",
                     pages.CARD_URL, READ_EVERY_S)
            while passes is None or done < passes:
                started = time.monotonic()
                try:
                    reader.tick()
                except Exception as exc:     # one bad pass never ends the reader
                    log.warning("pass failed: %s: %s", type(exc).__name__, exc)
                done += 1
                time.sleep(max(0.0, READ_EVERY_S - (time.monotonic() - started)))
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    return 0
