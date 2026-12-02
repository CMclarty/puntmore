"""Signing in to Betfair, and the limits on it.

Plain fill and click on the header's sign-in form of a page already open (`pages.USER_FIELD`,
`pages.PASSWORD_FIELD`, `pages.SUBMIT_BUTTON`, seen on the signed-out pages saved on 1 Dec 2026),
with BETFAIR_USERNAME and BETFAIR_PASSWORD from `dogsreader/.env` (Callum: "it's a dummy
account"). What the page does after "Log In" is pressed (where it goes, what a wrong password or
a two-factor request looks like) has NOT been seen: a sign-in is judged only by the next reads of
the page, which must stop showing the sign-in form within `SETTLE_S`, or it failed.

The limits (the Scraper's, `scraper/login.py`): one attempt per logout; at most `MAX_SIGNINS` in
`WINDOW_H` hours, each written down before it is sent (no record, no sign-in); a failed attempt,
the limit reached or no login in .env stops the reader until a person runs `python -m dogsreader
resume`, which also forgets the times. It never types a two-factor code (it fills two fields and
presses one button, nothing else) and never answers a challenge.

The password is never logged or written anywhere and never goes in a url: while the button is
pressed, any request whose url names the password field is aborted inside Chrome (a form Chrome
would send itself as a GET); the form's own POST carries it in its body. A reason returned from
here has both credentials struck out.
"""
from __future__ import annotations

import html
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote, quote_plus

from . import pages
from .handoff import read_json, write_json

MAX_SIGNINS = 3
WINDOW_H = 6
SETTLE_S = 30.0            # after "Log In" is pressed, how long the form may still show
PRESS_WAIT_S = 20.0        # one attempt, filling to watching the page move, at most
NOTE = "signin.json"       # {"sent": [epoch, ...]}
WHY_MAX = 160


def _note(data_dir: Path) -> dict:
    return read_json(Path(data_dir) / NOTE) or {}


def sent(data_dir: Path, now: float) -> list[float]:
    times = _note(data_dir).get("sent")
    return [t for t in (times if isinstance(times, list) else [])
            if isinstance(t, (int, float)) and now - t < WINDOW_H * 3600]


def allowed(data_dir: Path, now: float) -> bool:
    return len(sent(data_dir, now)) < MAX_SIGNINS


def record_sent(data_dir: Path, now: float) -> bool:
    """Write the sign-in down before it is sent. False when it could not be: then none is sent."""
    try:
        write_json(Path(data_dir) / NOTE, {"sent": sent(data_dir, now) + [now]})
        return True
    except OSError:
        return False


def forget(data_dir: Path) -> None:
    (Path(data_dir) / NOTE).unlink(missing_ok=True)


def scrub(text: str, creds: tuple[str, str]) -> str:
    """Both credentials struck out (as typed, url- and html-encoded, any case), then cut."""
    text = " ".join(str(text).split())
    forms = {" ".join(v.split()) for c in creds if c
             for v in (c, quote(c), quote_plus(c), html.escape(c))}
    for v in sorted(forms - {""}, key=len, reverse=True):
        text = re.sub(re.escape(v), "***", text, flags=re.I)
    return text[:WHY_MAX]


_PASSWORD_IN_URL = re.compile(r"(?:^|[?&;#])password=", re.I)


def names_password(url: str) -> bool:
    """A url carrying the password field (a form Chrome sends itself as a GET)."""
    return bool(_PASSWORD_IN_URL.search(url or ""))


def attempt(page, creds: tuple[str, str], timeout_s: float = PRESS_WAIT_S) -> Optional[str]:
    """Fill the two fields and press "Log In" on `page`. None when it was pressed (the next
    reads say whether it took); else a short reason, scrubbed. Never raises."""
    end = time.monotonic() + timeout_s

    def left() -> int:
        return max(1, int((end - time.monotonic()) * 1000))

    stopped = []

    def stop(route):
        stopped.append(True)
        route.abort()

    step = "form"
    try:
        user = page.locator(pages.USER_FIELD).first
        password = page.locator(pages.PASSWORD_FIELD).first
        button = page.locator(pages.SUBMIT_BUTTON).first
        if not (user.count() and password.count() and button.count()):
            return "no sign-in form on the page"
        step = "username"
        user.fill(creds[0], timeout=left())
        step = "password"
        password.fill(creds[1], timeout=left())
        step = "press"
        page.route(names_password, stop)
        try:
            button.click(timeout=left())
            page.wait_for_timeout(min(1000, left()))
        finally:
            try:
                page.unroute(names_password, stop)
            except Exception:
                pass
        if stopped:
            return "the form was not sent by the page's own script (stopped: password in a url)"
        return None
    except Exception as exc:
        name = exc.__class__.__name__
        return scrub(f"{name} ({step})", creds)
