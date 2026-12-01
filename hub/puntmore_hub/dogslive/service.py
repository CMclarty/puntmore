"""The live dogs service (`puntmore dogslive`, unit `puntmore-dogslive.service`).

Once a second it reads the price source, works the four fair prices on the Hub (`sums.py`) and
posts the race, the traps and the prices to Render (`POST /api/dogs-live/state`, the `ingest`
grant on the Hub's key). A post goes only when something changed, and the same state is sent
again every HEARTBEAT_S seconds so the page can tell a quiet race from a dead Hub. Render only
relays it; nothing is stored there.

A post that fails is not retried in a loop: the state stays unsent and the next pass, a second
later, sends whatever is newest. A failing source or post is logged and never ends the service.
The key is never logged.

Off unless `PUNTMORE_DOGSLIVE=1`, and it needs `PUNTMORE_RENDER_HTTP` and
`PUNTMORE_RENDER_API_KEY`; without them it says so and exits 0, so the unit stays down quietly.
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
from .source import DummySource, PriceSource, Snapshot
from .sums import fair_prices

log = logging.getLogger("puntmore.dogslive")

EVERY_S = 1.0          # how often the source is read and a change posted
HEARTBEAT_S = 3        # the same state again at least this often (the page calls it old after 5 s)
TIMEOUT_S = 4.0        # one post; under EVERY_S + HEARTBEAT_S so a slow Render cannot pile up
PATH = "/api/dogs-live/state"
LOG_FAILURES_EVERY = 60    # a failing post is logged the first time and then every 60th


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat()


def build_payload(snap: Snapshot) -> dict:
    """What Render is sent: the source's name, the race, the traps in the market in trap order
    (a trap with no lay has `lay` null) and the four fair prices worked here."""
    return {
        "source": snap.source,
        "race": {"track": snap.race.track, "off": _iso(snap.race.off)},
        "traps": [{"trap": t, "back": back, "lay": lay} for t, (back, lay) in sorted(snap.traps.items())],
        "fair": fair_prices(snap.traps),
        "priced_at": _iso(snap.priced_at),
    }


def _same_state(p: dict) -> str:
    """The payload less its read time: what decides whether anything changed."""
    return json.dumps({k: v for k, v in p.items() if k != "priced_at"}, sort_keys=True)


def configured(cfg: Settings) -> bool:
    return bool((cfg.render_http or "").strip() and (cfg.render_api_key or "").strip())


def post_state(cfg: Settings, payload: dict, opener: Callable = urllib.request.urlopen) -> Optional[int]:
    """POST one state to Render. Render's status code, or None when Render was not reached.
    Never raises for a network or HTTP failure."""
    url = cfg.render_http.strip().rstrip("/") + PATH
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
        "X-API-Key": cfg.render_api_key.strip(), "Content-Type": "application/json",
        "User-Agent": "puntmore-hub"})
    try:
        with opener(req, timeout=TIMEOUT_S) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.debug("post failed: %s", type(exc).__name__)
        return None


def run(cfg: Settings, source: PriceSource, *, post: Callable = post_state,
        sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        passes: Optional[int] = None) -> int:
    """Read, sum and post once every EVERY_S until stopped (or `passes` passes, for the tests).
    Returns the passes run."""
    sent_state: Optional[str] = None
    sent_at = float("-inf")
    failures = 0
    done = 0
    while passes is None or done < passes:
        started = clock()
        try:
            snap = source.read(now())
            if snap is not None:
                payload = build_payload(snap)
                state = _same_state(payload)
                if state != sent_state or started - sent_at >= HEARTBEAT_S:
                    status = post(cfg, payload)
                    if status is not None and 200 <= status < 300:
                        if failures:
                            log.info("Render is taking the prices again after %d failed post(s)", failures)
                        sent_state, sent_at, failures = state, started, 0
                    else:
                        failures += 1
                        if failures == 1 or failures % LOG_FAILURES_EVERY == 0:
                            log.warning("post to Render failed (%s); %d in a row, next pass tries again",
                                        "not reached" if status is None else f"answered {status}", failures)
        except Exception as exc:   # one bad pass never ends the service
            failures += 1
            if failures == 1 or failures % LOG_FAILURES_EVERY == 0:
                log.warning("pass failed: %s: %s", type(exc).__name__, exc)
        done += 1
        if passes is not None and done >= passes:
            break
        sleep(max(0.0, EVERY_S - (clock() - started)))
    return done


def make_source(cfg: Settings) -> PriceSource:
    """The price source. Slice 1 has the dummy only."""
    return DummySource()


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
    log.info("live dogs prices: posting %s prices to %s%s every %.0f s", src.name,
             cfg.render_http.strip().rstrip("/"), PATH, EVERY_S)
    run(cfg, src, passes=passes)
    return 0
