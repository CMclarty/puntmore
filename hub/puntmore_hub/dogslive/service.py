"""The live dogs service (`puntmore dogslive`, unit `puntmore-dogslive.service`).

Once a second it reads the day's card from the price source and takes the race in focus: always
the next race to go off, moving to the following one the moment its off time passes
(`source.focus`; the phone chooses nothing). It reads that one race's prices, works the four
fair prices on the Hub (`sums.py`) and posts the upcoming races, the race in focus, its traps
and its prices to Render (`POST /api/dogs-live/state`, the `ingest`
grant on the Hub's key). A post goes only when something changed, and the same state is sent
again every HEARTBEAT_S seconds so the page can tell a quiet race from a dead Hub. Render only
relays it; nothing is stored there. A Render from before the race list (mid-deploy) refuses the
new keys; the Hub then sends the old shape for OLD_RENDER_S and tries again.

A post that fails is not retried in a loop: the state stays unsent and the next pass sends
whatever is newest. While posts (or the source) keep failing the passes back off (BACKOFF_S: 1, 2, 5, then every
10 s) so a Render that is down is not hammered; the first success puts it back to once a second.
A refusal is logged with Render's `detail`. A failing source or post is logged and never ends
the service. The key is never logged.

Off unless `PUNTMORE_DOGSLIVE=1`, and it needs `PUNTMORE_RENDER_HTTP` and
`PUNTMORE_RENDER_API_KEY`; without them it says so and exits 0, so the unit stays down quietly.
The source is `PUNTMORE_DOGSLIVE_SOURCE`: the dummy (default) or "betfair", the Betfair reader's
hand-off file (`betfair.py`). A source that has nothing live for the race in focus gives no
snapshot, so nothing is posted and the page shows the prices as old, never as live.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Optional

from ..config import Settings
from .source import DummySource, PriceSource, Race, Snapshot, focus, upcoming
from .sums import fair_prices

log = logging.getLogger("puntmore.dogslive")

EVERY_S = 1.0          # how often the source is read and a change posted
HEARTBEAT_S = 3        # the same state again at least this often (the page calls it old after 5 s)
TIMEOUT_S = 4.0        # one post; under EVERY_S + HEARTBEAT_S so a slow Render cannot pile up
PATH = "/api/dogs-live/state"
LOG_FAILURES_EVERY = 60    # a failing post is logged the first time and then every 60th
BACKOFF_S = (1.0, 2.0, 5.0, 10.0)    # the wait after the 1st, 2nd, 3rd and later failures in a row
DETAIL_CHARS = 300         # of Render's answer to a refused post, in the log
# A Render still on the version before the race list refuses `races` and `race.id` (its schema
# forbids keys it does not know). For this long after such a refusal the Hub posts the old shape,
# then tries the new one again: either side may deploy first.
OLD_RENDER_S = 60.0


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat()


def _race(r: Race) -> dict:
    return {"id": r.id, "track": r.track, "off": _iso(r.off)}


def build_payload(snap: Snapshot, races: Optional[list[Race]] = None) -> dict:
    """What Render is sent: the source's name, the upcoming races in off-time order (`races`,
    sent whole with every post: a day's card is a few kilobytes), the race in focus, its traps
    in trap order (a trap with no lay has `lay` null) and the four fair prices worked here."""
    return {
        "source": snap.source,
        "races": [_race(r) for r in (races or [])],
        "race": _race(snap.race),
        "traps": [{"trap": t, "back": back, "lay": lay} for t, (back, lay) in sorted(snap.traps.items())],
        "fair": fair_prices(snap.traps),
        "priced_at": _iso(snap.priced_at),
    }


def old_shape(payload: dict) -> dict:
    """The payload as a Render from before the race list takes it: no `races`, no race id."""
    out = {k: v for k, v in payload.items() if k != "races"}
    out["race"] = {k: v for k, v in payload["race"].items() if k != "id"}
    return out


def _is_old_render(status: Optional[int], detail: Optional[str]) -> bool:
    return status == 422 and bool(detail) and "Extra inputs are not permitted" in detail


def _same_state(p: dict) -> str:
    """The payload less its read time: what decides whether anything changed."""
    return json.dumps({k: v for k, v in p.items() if k != "priced_at"}, sort_keys=True)


def configured(cfg: Settings) -> bool:
    return bool((cfg.render_http or "").strip() and (cfg.render_api_key or "").strip())


def _detail(body: bytes, key: str) -> Optional[str]:
    """Render's `detail` from a refused post's body (its JSON `detail`, or the start of the
    text), cut to DETAIL_CHARS. The key is struck out if it is ever in it."""
    text = body.decode("utf-8", "replace") if body else ""
    try:
        detail = json.loads(text).get("detail")
        text = detail if isinstance(detail, str) else json.dumps(detail)
    except (ValueError, AttributeError):
        pass
    text = " ".join(text.split())[:DETAIL_CHARS]
    if key:
        text = text.replace(key, "[key]")
    return text or None


def post_state(cfg: Settings, payload: dict,
               opener: Callable = urllib.request.urlopen) -> tuple[Optional[int], Optional[str]]:
    """POST one state to Render: (Render's status code, its `detail` when it refused the post),
    or (None, None) when Render was not reached. Never raises for a network or HTTP failure."""
    url = cfg.render_http.strip().rstrip("/") + PATH
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
        "X-API-Key": cfg.render_api_key.strip(), "Content-Type": "application/json",
        "User-Agent": "puntmore-hub"})
    try:
        with opener(req, timeout=TIMEOUT_S) as resp:
            resp.read()
            return resp.status, None
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read() or b""
        except (OSError, ValueError, AttributeError):
            body = b""
        return exc.code, _detail(body, cfg.render_api_key.strip())
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.debug("post failed: %s", type(exc).__name__)
        return None, None


def wait_after(failures: int) -> float:
    """Seconds from the start of one pass to the next: EVERY_S while posts go through, longer
    while they keep failing."""
    if failures <= 0:
        return EVERY_S
    return BACKOFF_S[min(failures, len(BACKOFF_S)) - 1]


def run(cfg: Settings, source: PriceSource, *, post: Callable = post_state,
        sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        passes: Optional[int] = None) -> int:
    """Read, sum and post once every EVERY_S until stopped (or `passes` passes, for the tests).
    Returns the passes run."""
    sent_state: Optional[str] = None
    sent_at = float("-inf")
    failures = 0
    last_said: Optional[tuple] = None
    old_render_until = float("-inf")
    done = 0
    while passes is None or done < passes:
        started = clock()
        try:
            at = now()
            card = source.card(at)
            race = focus(card, at)
            snap = source.read(race.id, at) if race is not None else None
            if snap is not None:
                payload = build_payload(snap, upcoming(card, at))
                state = _same_state(payload)
                if state != sent_state or started - sent_at >= HEARTBEAT_S:
                    if started < old_render_until:
                        status, detail = post(cfg, old_shape(payload))
                    else:
                        status, detail = post(cfg, payload)
                        if _is_old_render(status, detail):
                            log.info("Render does not take the race list yet; sending the old shape "
                                     "for %.0f s", OLD_RENDER_S)
                            old_render_until = started + OLD_RENDER_S
                            status, detail = post(cfg, old_shape(payload))
                    if status is not None and 200 <= status < 300:
                        if failures:
                            log.info("Render is taking the prices again after %d failed post(s)", failures)
                        sent_state, sent_at, failures, last_said = state, started, 0, None
                    else:
                        failures += 1
                        said = (status, detail)
                        if failures == 1 or failures % LOG_FAILURES_EVERY == 0 or said != last_said:
                            how = "not reached" if status is None else f"answered {status}"
                            if detail:
                                how += f": {detail}"
                            log.warning("post to Render failed (%s); %d in a row, next try in %.0f s",
                                        how, failures, wait_after(failures))
                        last_said = said
        except Exception as exc:   # one bad pass never ends the service
            failures += 1
            if failures == 1 or failures % LOG_FAILURES_EVERY == 0:
                log.warning("pass failed: %s: %s", type(exc).__name__, exc)
        done += 1
        if passes is not None and done >= passes:
            break
        sleep(max(0.0, wait_after(failures) - (clock() - started)))
    return done


SOURCES = ("dummy", "betfair")


def make_source(cfg: Settings) -> Optional[PriceSource]:
    """The price source `PUNTMORE_DOGSLIVE_SOURCE` names: "dummy" (the default, invented prices)
    or "betfair", the Betfair reader's hand-off file (`betfair.py`). None for any other name."""
    if cfg.dogslive_source == "dummy":
        return DummySource()
    if cfg.dogslive_source == "betfair":
        from .betfair import BetfairFileSource
        return BetfairFileSource(cfg.dogsreader_file)
    return None


def main(cfg: Settings, source: Optional[PriceSource] = None, passes: Optional[int] = None) -> int:
    """`puntmore dogslive`: 0 when switched off or not configured (said in the log), else runs."""
    if not cfg.dogslive:
        log.info("live dogs prices are off; PUNTMORE_DOGSLIVE=1 in the Hub's .env turns them on")
        return 0
    if not configured(cfg):
        log.warning("live dogs prices are on but PUNTMORE_RENDER_HTTP or PUNTMORE_RENDER_API_KEY is "
                    "not set; nothing is posted")
        return 0
    src = source or make_source(cfg)
    if src is None:
        log.warning("PUNTMORE_DOGSLIVE_SOURCE=%r is not a price source (%s); nothing is posted",
                    cfg.dogslive_source, " or ".join(SOURCES))
        return 0
    log.info("live dogs prices: posting %s prices to %s%s every %.0f s", src.name,
             cfg.render_http.strip().rstrip("/"), PATH, EVERY_S)
    run(cfg, src, passes=passes)
    return 0
