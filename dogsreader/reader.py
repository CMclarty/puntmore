"""The Betfair reader's loop: two pages at most, one race read once a second.

The card page (`pages.CARD_URL`, the greyhound page's schedule) is loaded at start, every
`CARD_RELOAD_S` and on a new London day, and its DOM read every `CARD_READ_EVERY_S` (a DOM read is
no request). The race in focus is always the next race on the card to go off, by its scheduled off
time to the second: the Hub's rule (`hub/puntmore_hub/dogslive/source.py`, `focus`) and the page's,
so all three agree. ONE race page is open, the race in focus; its DOM is read once a second; at the
off the same tab is sent to the next race. Nothing else is loaded, and nothing on either page is
clicked except the sign-in form's "Log In" (`signin.py`): no price, no betslip, no tab, no cookie
banner.

Two modes. OBSERVE (the default, and the only one possible until `pages.SIGNED_IN_MARK` is known):
it signs in, keeps its two pages and saves them (`SAVE_*`) for a person to read, and `live.json`
never says live. LIVE (`PUNTMORE_DOGSREADER_LIVE=1`, refused while no signed-in mark is known): a
race's prices are handed over as live only when all hold, every second:
- the race page's own read carries the signed-in mark and no signed-out mark (the card page's older
  answer never counts for the race's prices);
- the race was read whole (`pages.parse_race`);
- something in its price cells (a price or the money) changed within `STILL_NEAR_S` (20 s) when
  the off is within 10 minutes, `STILL_FAR_S` (60 s) further out, or the page was loaded within
  that time. A page that has not moved for longer is not live, and is reloaded at most once every
  `RELOAD_STILL_S` (60 s), under the load cap. The builder's call: the saved pages show the
  market trading (£97 matched at 09:47, £3,127 at 11:01) but not how often the page redraws.

A challenge or refusal (`scraper.browser.blocked`), a failed sign-in, the sign-in limit or no login
in .env stops it: nothing more is loaded or pressed, nothing is live, its status says why, the
pages stay for a person to look at on the screen, and `python -m dogsreader resume` starts it again.

Loads are spaced (`LOAD_GAP_S`), capped (`MAX_LOADS_PER_HOUR`), and a load that fails waits
`RETRY_LOAD_S`. A page that has closed (a crash) is opened again under the same cap. Every page call
has a time limit (Playwright's defaults set in `run`); a pass that hangs anyway is ended by the
watchdog, which exits the process (`HANG_S`), and `MAX_FAILED_TICKS` failed passes in a row exit it
non-zero, so systemd restarts it (5 starts in 10 minutes, then the unit stays failed).
"""
from __future__ import annotations

import logging
import os
import shutil
import signal
import threading
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Mapping, Optional

from scraper import browser

from . import config, pages, signin
from .handoff import iso, live_doc, read_json, write_json
from .pages import CardRace, Login, RaceRead

log = logging.getLogger("dogsreader")

READ_EVERY_S = 1.0           # the race page's DOM
CARD_READ_EVERY_S = 30.0     # the card page's DOM
CARD_RELOAD_S = 900.0        # the card page itself: every 15 minutes, and on a new day
LOAD_GAP_S = 5.0             # between any two loads
MAX_LOADS_PER_HOUR = 40      # a brake, far above the ~20 an hour a busy evening needs
RETRY_LOAD_S = 60.0          # after a load that failed
BLOCK_CHECK_EVERY_S = 5.0    # the race page's challenge check
STILL_NEAR_S = 20.0          # live only while the price cells moved this recently, off within 10 min
STILL_FAR_S = 60.0           # ... and further from the off
NEAR_OFF = timedelta(minutes=10)
RELOAD_STILL_S = 60.0        # a race page that has stopped moving is reloaded at most this often
LOAD_TIMEOUT_MS = 30_000
PAGE_TIMEOUT_MS = 15_000     # every other page call (Playwright's default time limit, set in `run`)
HANG_S = 90.0                # a pass running longer than this: the watchdog exits the process
MAX_FAILED_TICKS = 30        # failed passes in a row before the process exits non-zero
SAVE_AFTER_LOAD_S = 5.0      # OBSERVE: a race page is saved this long after it loads
SAVES_PER_DAY = 40           # OBSERVE: saves a London day, at most
SAVES_KEPT = 120             # OBSERVE: saves kept in all, the oldest pruned
STOP_FILE = "stopped.json"   # {"why": ..., "at": ...}: present = stopped until `resume`
SCREEN_ENV = "puntmore-screen.env"   # where the Scraper's screen writes its DISPLAY


def london_day(now: datetime) -> date:
    return now.astimezone(pages.LONDON).date()


def next_race(card: list[CardRace], now: datetime) -> Optional[CardRace]:
    """The race in focus: the next on the card to go off (gone at its off, to the second)."""
    ahead = [r for r in card if now < r.off]
    return min(ahead, key=lambda r: (r.off, r.track, r.id)) if ahead else None


def still_limit(race: CardRace, now: datetime) -> float:
    return STILL_NEAR_S if race.off - now <= NEAR_OFF else STILL_FAR_S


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


# ---- where it may run ----------------------------------------------------------------------------

def screen_problem(environ: Optional[Mapping[str, str]] = None) -> Optional[str]:
    """Why Chrome must not start here, or None: its display must be the Scraper's virtual screen
    (the DISPLAY `puntmore-screen` wrote to $XDG_RUNTIME_DIR/puntmore-screen.env) and there must be
    no Wayland display, so a run by hand in a desktop terminal cannot open a window on Callum's
    desktop."""
    env = os.environ if environ is None else environ
    runtime = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    wanted = None
    try:
        for line in (Path(runtime) / SCREEN_ENV).read_text().splitlines():
            if line.startswith("DISPLAY="):
                wanted = line.split("=", 1)[1].strip()
    except OSError:
        return f"the Scraper's screen is not running (no {Path(runtime) / SCREEN_ENV})"
    if not wanted:
        return f"{Path(runtime) / SCREEN_ENV} names no DISPLAY"
    if env.get("WAYLAND_DISPLAY"):
        return "WAYLAND_DISPLAY is set: this is a desktop session, not the Scraper's screen"
    if env.get("DISPLAY") != wanted:
        return (f"DISPLAY is {env.get('DISPLAY')!r}, not the Scraper's screen {wanted!r}; run it "
                "as the unit puntmore-dogsreader")
    return None


# ---- OBSERVE mode's saved pages ------------------------------------------------------------------

def saves_dir(cfg: config.Settings) -> Path:
    return cfg.data_dir / "saved"


def saves_on(cfg: config.Settings, day: date) -> int:
    d = saves_dir(cfg)
    return sum(1 for p in d.iterdir() if p.is_dir() and p.name.startswith(day.strftime("%Y%m%d"))) if d.is_dir() else 0


def prune_saves(cfg: config.Settings, keep: int = SAVES_KEPT) -> None:
    d = saves_dir(cfg)
    if not d.is_dir():
        return
    dirs = sorted(p for p in d.iterdir() if p.is_dir())
    for p in dirs[:max(0, len(dirs) - keep)]:
        shutil.rmtree(p, ignore_errors=True)


# ---- the loop ------------------------------------------------------------------------------------

class Reader:
    """One pass a second (`tick`). `ctx` is a Playwright persistent context, or the tests' fake."""

    def __init__(self, cfg: config.Settings, ctx, *,
                 mono: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 creds: Callable[[config.Settings], Optional[tuple[str, str]]] = config.credentials,
                 mark: Optional[str] = None):
        self.cfg, self.ctx = cfg, ctx
        self.mono, self.wall, self.now, self.creds = mono, wall, now, creds
        self.mark = mark if mark is not None else pages.SIGNED_IN_MARK
        self.live_mode = bool(cfg.live and self.mark)
        self.card_page = None
        self.race_page = None
        self.card: list[CardRace] = []
        self.card_why: Optional[str] = None
        self.card_tab = ""
        self.card_day: Optional[date] = None
        self.card_loaded_at: Optional[float] = None
        self.card_read_at: Optional[datetime] = None
        self.card_next_read = float("-inf")
        self.card_login: Optional[Login] = None
        self.race_for: Optional[str] = None
        self.race_loaded_at = float("-inf")
        self.race_login: Optional[Login] = None
        self.read: Optional[RaceRead] = None
        self.read_at: Optional[datetime] = None
        self.read_why: Optional[str] = None
        self.cells: Optional[str] = None
        self.cells_at: Optional[datetime] = None      # when the price cells last moved, or the page loaded
        self.next_block_check = float("-inf")
        self.loads: deque[float] = deque()
        self.last_load = float("-inf")
        self.retry_at = float("-inf")
        self.pressed_at: Optional[float] = None
        self.tried_this_logout = False
        self.seen_signed_in = False
        self.save_at: Optional[float] = None
        self.save_why = ""
        self.state = "starting"
        self.why: Optional[str] = None

    # -- pages and loads --

    def _tidy(self) -> None:
        """Closed pages forgotten (opened again under the load cap); at most our two pages: anything
        else the context holds (a pop-up) is closed."""
        if self.card_page is not None and _closed(self.card_page):
            log.warning("the card page closed; opening it again")
            self.card_page, self.card_loaded_at, self.card_login = None, None, None
        if self.race_page is not None and _closed(self.race_page):
            log.warning("the race page closed; opening it again")
            self._forget_race()
        mine = [p for p in (self.card_page, self.race_page) if p is not None]
        for p in list(self.ctx.pages):
            if not any(p is m for m in mine):
                if self.card_page is None and not _closed(p):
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
            got = page.evaluate(pages.EXTRACT_JS, pages.extract_arg(content, self.mark))
        except Exception:
            return None
        if not isinstance(got, dict):
            return None
        return str(got.get("html") or ""), str(got.get("url") or "")

    # -- one pass --

    def tick(self) -> bool:
        """One pass. False when it failed to read what it should have (counted in `run`)."""
        now = self.now()
        self.why = None
        if stopped(self.cfg):
            self._stopped_pass(now)
            return True
        self._tidy()
        if self.card_page is None:
            self.card_page = self.ctx.new_page()
        ok = self._card_pass(now)
        if stopped(self.cfg):
            self._stopped_pass(now)
            return True
        focus = next_race(self.card, now)
        if focus is None:
            self._close_race()
            self.state = "no races"
            self.why = self.why or self.card_why or "no race ahead on today's card"
            self._write(now, None)
            return ok
        if self.race_page is not None and self.race_for == focus.id:
            ok = self._read_race(now, focus) and ok
            if stopped(self.cfg):
                self._stopped_pass(now)
                return True
        if not self._signed_in_pass(now, focus):
            self._write(now, focus)
            return ok
        if self.race_for != focus.id:
            if self.race_for is not None and self.race_page is not None:
                self._save_soon("at-off", 0.0)        # OBSERVE: the last race as it is at its off
                self._maybe_save(now)
            self._open_race(now, focus)
        elif self._still_for(now, focus) and self.mono() - self.race_loaded_at >= RELOAD_STILL_S:
            log.info("race %s: prices still for %.0f s; reloading its page", focus.id, self._still_for(now, focus))
            self._open_race(now, focus)
        if stopped(self.cfg):
            self._stopped_pass(now)
            return True
        self._maybe_save(now)
        self._write(now, focus)
        return ok

    def _stopped_pass(self, now: datetime) -> None:
        hold = stopped(self.cfg) or {}
        self.state, self.why = "stopped", hold.get("why") or "stopped"
        self.pressed_at, self.tried_this_logout = None, False
        self._write(now, next_race(self.card, now), force_not_live=True)

    def _card_pass(self, now: datetime) -> bool:
        m = self.mono()
        today = london_day(now)
        if self.card_day is not None and self.card_day != today and self.card:
            # Never yesterday's card re-dated to today: dropped until today's is loaded.
            self.card, self.card_read_at, self.card_why = [], None, "a new day: waiting for today's card"
        due = (self.card_loaded_at is None or m - self.card_loaded_at >= CARD_RELOAD_S
               or self.card_day != today)
        if due and self.pressed_at is None:
            self.state = "loading"
            if self._load(self.card_page, pages.CARD_URL, "the greyhound card"):
                self.card_loaded_at, self.card_day = m, today
                self.card_next_read = float("-inf")
        if self.card_loaded_at is None or self.card_day != today or m < self.card_next_read:
            return True
        return self._read_card(now)

    def _read_card(self, now: datetime) -> bool:
        self.card_next_read = self.mono() + CARD_READ_EVERY_S
        got = self._extract(self.card_page, pages.CARD_CONTENT)
        if got is None:
            self.card_why, self.card_login = "the card page could not be read this time", None
            return False
        card = pages.parse_card(got[0], self.card_day, self.mark)   # the day it was loaded
        self.card_login = card.login
        if card.why:
            self.card_why = card.why
            return True
        self.card, self.card_why, self.card_tab, self.card_read_at = card.races, None, card.tab, now
        if self.race_page is None:
            self._check_block(self.card_page, "the greyhound card")
        return True

    def _login(self) -> Optional[Login]:
        """Once a race page is loaded, ONLY its own answer (None when its last read failed: not
        signed in); before that, the card page's."""
        if self.race_page is not None and self.race_for is not None:
            return self.race_login
        return self.card_login

    def _signed_in_pass(self, now: datetime, focus: CardRace) -> bool:
        """True when the page looks signed in (enough to open the race and observe; the race's own
        signed-in mark is checked again before anything is live). Otherwise signs in when it may
        (once per logout) and says why not."""
        lg = self._login()
        if lg is not None and lg.looks_signed_in:
            if not self.seen_signed_in or self.pressed_at is not None:
                log.info("signed in (the page shows no sign-in form)")
                self._save_soon("signed-in", 0.0)
            self.seen_signed_in = True
            self.pressed_at, self.tried_this_logout = None, False
            return True
        if lg is None or not lg.signed_out:
            self.state = "not live"
            self.why = ("cannot tell whether signed in: the page shows neither the sign-in form "
                        "nor its header" if self.card_loaded_at is not None else self.why or "starting")
            return False
        self.seen_signed_in = False
        self.state = "signing in"
        if self.pressed_at is not None:
            if self.mono() - self.pressed_at < signin.SETTLE_S:
                self.why = "signed out: waiting for the sign-in to take"
                if self.race_for is None:
                    self._read_card(now)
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
        page = self.race_page if self.race_for is not None else self.card_page
        self.tried_this_logout = True
        log.info("signed out: signing in on the %s page", "race" if page is self.race_page else "card")
        why = signin.attempt(page, creds)
        if why:
            stop(self.cfg, f"the sign-in failed: {why}", now)
            return False
        self.pressed_at = self.mono()
        self.why = "signed out: Log In pressed, waiting for it to take"
        return False

    def _forget_race(self) -> None:
        self.race_page, self.race_for, self.read, self.read_at = None, None, None, None
        self.race_login, self.cells, self.cells_at = None, None, None

    def _close_race(self) -> None:
        if self.race_page is not None:
            try:
                self.race_page.close()
            except Exception:
                pass
        self._forget_race()

    def _check_block(self, page, what: str) -> bool:
        why = browser.blocked(page)
        if why:
            stop(self.cfg, f"{what}: {why} (a challenge is never answered)", self.now())
            return True
        return False

    def _open_race(self, now: datetime, focus: CardRace) -> None:
        """Load the race in focus in the one race tab (a new race, or the same one reloaded)."""
        if self.race_page is None:
            self.race_page = self.ctx.new_page()
        self.state = "loading"
        moving = self.race_for != focus.id
        if moving:
            self.read, self.read_at, self.race_login, self.race_for = None, None, None, None
        if not self._load(self.race_page, focus.url, f"race {focus.id} ({focus.track})"):
            self.why = self.why or f"waiting to open {focus.track}'s race"
            return
        self.race_for = focus.id
        self.race_loaded_at = self.mono()
        self.cells, self.cells_at = None, now
        self.race_login = None                       # until this load has been read
        self.next_block_check = self.mono() + BLOCK_CHECK_EVERY_S
        self._save_soon("race-loaded", SAVE_AFTER_LOAD_S)

    def _read_race(self, now: datetime, focus: CardRace) -> bool:
        if self.mono() >= self.next_block_check:
            self.next_block_check = self.mono() + BLOCK_CHECK_EVERY_S
            if self._check_block(self.race_page, f"race {focus.id}"):
                return True
        got = self._extract(self.race_page, pages.RACE_CONTENT)
        self.state = "reading"
        if got is None:
            self.read_why, self.read, self.race_login = "the race page could not be read this second", None, None
            return False
        html, url = got
        read = pages.parse_race(html, self.mark)
        self.race_login = read.login
        if pages.market_in(url) != focus.id:
            read.why, read.traps = "the race tab is not on the race in focus", {}
        elif read.ok and not pages.venue_matches(read, focus):
            read.why, read.traps = f"the page names {read.venue!r}, not the card's race", {}
        if self.read is not None and read.status != self.read.status:
            self._save_soon(f"status-{read.status or 'none'}", 0.0)
        if read.cells != self.cells:
            if self.cells is not None:
                self.cells_at = now
            self.cells = read.cells
        self.read, self.read_at, self.read_why = read, now, read.why
        return True

    def _still_for(self, now: datetime, focus: CardRace) -> float:
        """How long the race's price cells have been still past its limit (0 while they move)."""
        if self.cells_at is None:
            return 0.0
        still = (now - self.cells_at).total_seconds()
        return still if still > still_limit(focus, now) else 0.0

    # -- OBSERVE mode's saves --

    def _save_soon(self, why: str, after_s: float) -> None:
        if self.live_mode:
            return
        at = self.mono() + after_s
        if self.save_at is None or at < self.save_at:
            self.save_at, self.save_why = at, why

    def _maybe_save(self, now: datetime) -> None:
        if self.save_at is None or self.mono() < self.save_at:
            return
        why, self.save_at = self.save_why, None
        if saves_on(self.cfg, london_day(now)) >= SAVES_PER_DAY:
            log.info("not saving (%s): %d saves today already", why, SAVES_PER_DAY)
            return
        d = saves_dir(self.cfg) / f"{now.astimezone(pages.LONDON):%Y%m%d-%H%M%S}-{why}"
        try:
            d.mkdir(parents=True, exist_ok=True)
            for name, page in (("card", self.card_page), ("race", self.race_page)):
                if page is not None:
                    (d / f"{name}.html").write_text(page.content())
                    (d / f"{name}.url").write_text(page.url)
            shown = self.race_page if self.race_page is not None else self.card_page
            if shown is not None:
                browser.screenshot(shown, d / "screen.png")
            log.info("saved the pages: %s", d)
        except Exception as exc:
            log.warning("could not save the pages (%s): %s", why, type(exc).__name__)
        prune_saves(self.cfg)

    # -- the files --

    def _live_why(self, now: datetime, focus: Optional[CardRace], force_not_live: bool) -> Optional[str]:
        if force_not_live:
            return self.why or "stopped"
        if focus is None:
            return None
        if self.race_for != focus.id or self.read is None:
            return self.why or self.read_why or "the race page is not open yet"
        if self.read.why:
            return self.read.why
        if not self.live_mode:
            return ("OBSERVE mode: the race was read whole, and nothing is handed over as live "
                    "(PUNTMORE_DOGSREADER_LIVE=1, once a signed-in mark is known)")
        if not self.read.login.signed_in:
            return "the race page does not show the signed-in mark"
        still = self._still_for(now, focus)
        if still:
            return f"the prices have not moved for {still:.0f} s (limit {still_limit(focus, now):.0f} s)"
        return None

    def _write(self, now: datetime, focus: Optional[CardRace], force_not_live: bool = False) -> None:
        why = self._live_why(now, focus, force_not_live)
        read = self.read if (focus is not None and self.race_for == focus.id) else None
        signed = bool(read is not None and read.login.signed_in)
        doc = live_doc(now, signed_in=signed, card=self.card, card_read_at=self.card_read_at,
                       focus=focus, read=read, read_at=self.read_at if read else None, why=why)
        live = bool(doc["focus"] and doc["focus"]["live"])
        if not live and self.state == "reading":
            self.state = "observing" if not self.live_mode and read is not None and read.ok else "not live"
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
        lg = self._login()
        return {
            "at": iso(now), "mode": "live" if self.live_mode else "observe",
            "state": self.state, "live": live, "why": self.why,
            "signed_in": lg.word() if lg is not None else None,
            "looks_signed_in": bool(lg and lg.looks_signed_in),
            "focus": None if focus is None else {"id": focus.id, "track": focus.track,
                                                 "off": iso(focus.off), "url": focus.url},
            "last_read_at": iso(self.read_at),
            "prices_unchanged_since": iso(self.cells_at),
            "still_limit_s": still_limit(focus, now) if focus is not None else None,
            "status_on_page": self.read.status if self.read is not None else None,
            "non_runners": list(self.read.non_runners) if self.read is not None else [],
            "card": {"races": len(self.card), "ahead": sum(1 for r in self.card if now < r.off),
                     "tab": self.card_tab, "read_at": iso(self.card_read_at), "why": self.card_why},
            "pages_open": sum(1 for p in (self.card_page, self.race_page) if p is not None),
            "loads_last_hour": len(self.loads),
            "signins_in_window": len(signin.sent(self.cfg.data_dir, self.wall())),
            "signin_limit": f"{signin.MAX_SIGNINS} in {signin.WINDOW_H} h",
            "saves_today": saves_on(self.cfg, london_day(now)),
            "saves_dir": str(saves_dir(self.cfg)),
        }


def _closed(page) -> bool:
    try:
        return bool(page.is_closed())
    except Exception:
        return True


# ---- the service ---------------------------------------------------------------------------------

def write_off_status(cfg: config.Settings, why: str, state: str = "off") -> None:
    try:
        write_json(cfg.status_file, {"at": iso(datetime.now(timezone.utc)), "state": state, "live": False,
                                     "why": why, "signed_in": None, "focus": None, "last_read_at": None})
    except OSError:
        pass


class Watchdog:
    """Ends the process when a pass hangs (a page call that never returns): systemd restarts it."""

    def __init__(self, hang_s: float = HANG_S, exit: Callable[[int], None] = os._exit):
        self.hang_s, self.exit = hang_s, exit
        self.started: Optional[float] = None
        self._stop = threading.Event()

    def begin(self) -> None:
        self.started = time.monotonic()

    def end(self) -> None:
        self.started = None

    def poll(self, now: Optional[float] = None) -> bool:
        s = self.started
        if s is not None and (now if now is not None else time.monotonic()) - s > self.hang_s:
            log.error("a pass has hung for over %.0f s; exiting so systemd restarts the reader", self.hang_s)
            self.exit(3)
            return True
        return False

    def watch(self) -> None:
        def loop():
            while not self._stop.wait(5.0):
                self.poll()
        threading.Thread(target=loop, name="dogsreader-watchdog", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


def refuse(cfg: config.Settings) -> Optional[str]:
    """Why `run` must not start (said and written to its status), or None."""
    if cfg.live and not pages.SIGNED_IN_MARK:
        return ("live mode refused: no signed-in mark known yet. Run in OBSERVE mode (leave "
                "PUNTMORE_DOGSREADER_LIVE unset), read a saved signed-in page and fill in "
                "pages.SIGNED_IN_MARK first")
    return screen_problem()


def run(cfg: config.Settings, *, passes: Optional[int] = None) -> int:
    """`python -m dogsreader run`: 0 when switched off (said); 1 when it refuses to start (said);
    3 after MAX_FAILED_TICKS failed passes in a row; else reads until stopped by systemd."""
    if not cfg.enabled:
        why = "the Betfair reader is off; PUNTMORE_DOGSREADER=1 in dogsreader/.env turns it on"
        log.info(why)
        write_off_status(cfg, why)
        return 0
    why = refuse(cfg)
    if why:
        log.error(why)
        write_off_status(cfg, why, state="refused")
        return 1
    from playwright.sync_api import sync_playwright   # only here: the tests never start a browser

    cfg.profile_dir.mkdir(parents=True, exist_ok=True)
    kw = browser.launch_options(headless=False, environ=config.chrome_env())

    def _term(signum, frame):            # systemd's stop: close Chrome and its profile cleanly
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _term)
    dog = Watchdog()
    dog.watch()
    done, failed = 0, 0
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(cfg.profile_dir), executable_path=cfg.chrome_path, **kw)
        ctx.set_default_timeout(PAGE_TIMEOUT_MS)
        ctx.set_default_navigation_timeout(LOAD_TIMEOUT_MS)
        try:
            reader = Reader(cfg, ctx)
            log.info("Betfair reader running in %s mode: card %s, one race page, read every %.0f s",
                     "LIVE" if reader.live_mode else "OBSERVE", pages.CARD_URL, READ_EVERY_S)
            while passes is None or done < passes:
                started = time.monotonic()
                dog.begin()
                try:
                    ok = reader.tick()
                except Exception as exc:     # one bad pass never ends the reader; many do
                    log.warning("pass failed: %s: %s", type(exc).__name__, exc)
                    ok = False
                dog.end()
                failed = 0 if ok else failed + 1
                if failed >= MAX_FAILED_TICKS:
                    log.error("%d passes failed in a row; exiting so systemd restarts the reader", failed)
                    return 3
                done += 1
                time.sleep(max(0.0, READ_EVERY_S - (time.monotonic() - started)))
        finally:
            dog.stop()
            try:
                ctx.close()
            except Exception:
                pass
    return 0
